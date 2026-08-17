"""Drawing Review Orchestrator.

Loads pre-processed drawing data from the drawing cache (upload_id files),
builds a review context, runs the drawing_review agent, and stores the
result in memory (app.state.drawing_review_jobs).

No PHP API calls or Supabase writes — fully standalone.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from langchain_core.messages import HumanMessage

from backend.agent.registry import build_agent
from backend.auth.user_token import UserTokenAuth
from backend.config import get_settings
from backend.services.drawing_processor import build_review_context, load_processing_result
from backend.services.projects import fetch_user_projects
from backend.services.user_profile import fetch_user_profile

logger = logging.getLogger(__name__)


async def run_drawing_review(
    job_id: str,
    primary_upload_id: str,
    reference_upload_ids: list[str] | None,
    project_id: str,
    token: str,
    user_id: str,
    client_id: str,
    llm: Any,
    qdrant_client: Any,
    base_url: str = "",
    selected_rag_agents: list[str] | None = None,
    user_message: str = "",
) -> dict[str, Any]:
    """Run a drawing-vs-drawing AI review.

    Returns a dict with { job_id, status, review_text, review_meta, error }.
    """
    settings = get_settings()
    start_time = time.time()
    ref_ids = reference_upload_ids or []

    logger.info("=" * 80)
    logger.info("[DRAWING-REVIEW-PIPELINE] ============ STARTING DRAWING REVIEW ============")
    logger.info("[DRAWING-REVIEW-PIPELINE] Job ID: %s", job_id)
    logger.info("[DRAWING-REVIEW-PIPELINE] Primary upload_id: %s", primary_upload_id)
    logger.info("[DRAWING-REVIEW-PIPELINE] Reference upload_ids: %s", ref_ids or "none")
    logger.info("[DRAWING-REVIEW-PIPELINE] Project ID: %s", project_id)
    logger.info("[DRAWING-REVIEW-PIPELINE] RAG agents: %s", selected_rag_agents or [])
    logger.info("=" * 80)

    try:
        # Step 1: Load primary document from drawing cache
        logger.info("[DRAWING-REVIEW-PIPELINE] Step 1: Loading primary drawing data…")
        primary_result = await asyncio.get_event_loop().run_in_executor(
            None, load_processing_result, primary_upload_id
        )
        if not primary_result:
            raise ValueError(
                f"Primary drawing upload_id '{primary_upload_id}' not found. "
                "Upload the PDF first via /api/drawing/upload."
            )
        primary_context = await asyncio.get_event_loop().run_in_executor(
            None, build_review_context, primary_result
        )
        logger.info(
            "[DRAWING-REVIEW-PIPELINE] Step 1: ✓ Primary loaded (%s, %d pages)",
            primary_result.get("filename", "?"), primary_result.get("page_count", 0)
        )

        # Step 2: Load reference documents (optional, multiple)
        ref_contexts: list[str] = []
        if ref_ids:
            logger.info("[DRAWING-REVIEW-PIPELINE] Step 2: Loading %d reference drawing(s)…", len(ref_ids))
            for idx, ref_id in enumerate(ref_ids):
                ref_result = await asyncio.get_event_loop().run_in_executor(
                    None, load_processing_result, ref_id
                )
                if ref_result:
                    ctx = await asyncio.get_event_loop().run_in_executor(
                        None, build_review_context, ref_result
                    )
                    ref_contexts.append(ctx)
                    logger.info(
                        "[DRAWING-REVIEW-PIPELINE] Step 2: ✓ Reference %d loaded (%s, %d pages)",
                        idx + 1, ref_result.get("filename", "?"), ref_result.get("page_count", 0)
                    )
                else:
                    logger.warning(
                        "[DRAWING-REVIEW-PIPELINE] Step 2: Reference upload_id '%s' not found — skipping",
                        ref_id
                    )
        else:
            logger.info("[DRAWING-REVIEW-PIPELINE] Step 2: No reference drawings — skipping")

        # Step 3: Build agent
        logger.info("[DRAWING-REVIEW-PIPELINE] Step 3: Building drawing_review agent…")
        user_auth = UserTokenAuth(
            token=token,
            user_id=int(user_id) if user_id else 0,
            base_url=base_url or settings.zepth_cdn_url,
            client_id=client_id,
            subdomain=settings.zepth_subdomain,
        )
        project_data = fetch_user_projects(user_auth)
        projects = project_data.get("projects", [])
        user_profile = fetch_user_profile(user_auth)

        agent = build_agent(
            agent_type="drawing_review",
            auth=user_auth,
            base_url=base_url or settings.zepth_cdn_url,
            llm=llm,
            projects=projects,
            project_id=project_id,
            qdrant_client=qdrant_client,
            user_profile=user_profile,
            project_context=project_data,
            selected_rag_agents=selected_rag_agents or [],
        )
        logger.info("[DRAWING-REVIEW-PIPELINE] Step 3: ✓ Agent ready")

        # Step 4: Construct prompt — mirrors submittal_review_service pattern so
        # the agent knows which upload_ids to pass to get_drawing_extraction().
        logger.info("[DRAWING-REVIEW-PIPELINE] Step 4: Building review prompt…")
        prompt_parts = [
            f"[UPLOAD_ID: {primary_upload_id}]",
            "",
            "Please review the following construction drawings for discrepancies, dimensional accuracy, and spec compliance.",
            "",
            "=== PRIMARY DRAWING (EXTRACTED CONTENT) ===",
            primary_context,
        ]

        for i, ctx in enumerate(ref_contexts):
            label = f"REFERENCE DRAWING {i + 1}" if len(ref_contexts) > 1 else "REFERENCE DRAWING"
            prompt_parts += ["", f"=== {label} (EXTRACTED CONTENT) ===", ctx]

        # Tell the agent the upload_ids explicitly so it can call tools correctly
        prompt_parts += [
            "",
            f"Use upload_id '{primary_upload_id}' when calling get_drawing_extraction for the primary drawing.",
        ]
        if ref_ids:
            ref_id_list = ", ".join(f"'{r}'" for r in ref_ids)
            prompt_parts.append(
                f"Reference drawing upload_ids: {ref_id_list}."
            )

        if selected_rag_agents:
            agent_names = ", ".join(selected_rag_agents)
            prompt_parts.append(
                f"ONLY search these specification collections: {agent_names}. "
                "Do NOT search any other collections."
            )
        else:
            prompt_parts.append(
                "Cross-reference relevant specifications as appropriate."
            )

        if user_message.strip():
            prompt_parts += [
                "",
                "=== ADDITIONAL INSTRUCTIONS FROM USER ===",
                user_message.strip(),
            ]

        prompt_parts.append(
            "Generate a complete Drawing Review Report following the output format in your system prompt."
        )

        human_message = HumanMessage(content="\n".join(prompt_parts))
        logger.info("[DRAWING-REVIEW-PIPELINE] Step 4: ✓ Prompt built (length=%d chars)", len(human_message.content))

        # Step 5: Invoke agent (async, mirrors submittal_review_service)
        logger.info("[DRAWING-REVIEW-PIPELINE] Step 5: Invoking agent…")
        response = await agent.ainvoke({"messages": [human_message]})

        # Step 6: Extract review text
        messages = response.get("messages", [])
        review_text = ""
        for msg in reversed(messages):
            if hasattr(msg, "content") and isinstance(msg.content, str) and msg.content.strip():
                review_text = msg.content.strip()
                break

        elapsed = round((time.time() - start_time) * 1000)
        logger.info(
            "[DRAWING-REVIEW-PIPELINE] ✓ COMPLETE in %dms — review length: %d chars",
            elapsed, len(review_text)
        )

        return {
            "job_id": job_id,
            "status": "completed",
            "review_text": review_text,
            "review_meta": {
                "primary_upload_id": primary_upload_id,
                "reference_upload_ids": ref_ids,
                "selected_rag_agents": selected_rag_agents or [],
                "elapsed_ms": elapsed,
            },
            "error": None,
        }

    except Exception as exc:
        elapsed = round((time.time() - start_time) * 1000)
        logger.error(
            "[DRAWING-REVIEW-PIPELINE] FAILED in %dms: %s", elapsed, exc, exc_info=True
        )
        return {
            "job_id": job_id,
            "status": "failed",
            "review_text": None,
            "review_meta": None,
            "error": str(exc),
        }
