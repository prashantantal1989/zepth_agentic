"""Submittal Review Orchestrator.

Downloads documents, processes them, runs the submittal_review agent,
and saves the review result back to the Zepth database.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
import time
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage

from backend.agent.registry import build_agent
from backend.auth.user_token import UserTokenAuth
from backend.config import get_settings
from backend.services.document_downloader import (
    download_all_documents,
    save_ai_review,
    update_ai_review_status,
)
from backend.services.drawing_processor import (
    build_review_context,
    generate_upload_id,
    process_upload,
)
from backend.services.projects import fetch_user_projects
from backend.services.user_profile import fetch_user_profile

logger = logging.getLogger(__name__)


async def run_submittal_review(
    submittal_item_id: int,
    project_id: str,
    token: str,
    user_id: str,
    client_id: str,
    llm: Any,
    qdrant_client: Any,
    base_url: str,
    selected_rag_agents: list[str] | None = None,
    upload_id: str | None = None,
) -> dict[str, Any]:
    """Main orchestrator: download docs → process → run agent → save review.

    This runs as a background task. It communicates status back to the
    Zepth database via PHP API calls.
    """
    settings = get_settings()
    start_time = time.time()

    # Create temp working directory
    work_dir = Path(settings.upload_dir).parent / "reviews" / str(submittal_item_id)
    if not work_dir.is_absolute():
        work_dir = Path(__file__).resolve().parent.parent.parent / work_dir
    work_dir.mkdir(parents=True, exist_ok=True)

    try:
        # Step 1: Update status to "processing"
        logger.info("=" * 80)
        logger.info("[REVIEW-PIPELINE] ============ STARTING AI REVIEW ============")
        logger.info("[REVIEW-PIPELINE] Submittal Item ID: %d", submittal_item_id)
        logger.info("[REVIEW-PIPELINE] Project ID: %s", project_id)
        logger.info("[REVIEW-PIPELINE] User ID: %s", user_id)
        logger.info("[REVIEW-PIPELINE] Client ID: %s", client_id)
        logger.info("[REVIEW-PIPELINE] Base URL: %s", base_url)
        logger.info("[REVIEW-PIPELINE] Upload ID (drawing): %s", upload_id or "none")
        logger.info("[REVIEW-PIPELINE] Work Dir: %s", work_dir)
        logger.info("=" * 80)

        logger.info("[REVIEW-PIPELINE] Step 1/9: Updating status to 'processing'...")
        update_ai_review_status(
            token=token,
            submittal_item_id=submittal_item_id,
            project_id=project_id,
            status="processing",
            base_url=base_url,
            user_id=user_id,
        )
        logger.info("[REVIEW-PIPELINE] Step 1/9: ✓ Status updated to 'processing'")

        # Step 2: Download all documents
        logger.info("[REVIEW-PIPELINE] Step 2/9: Downloading documents...")
        cdn_url = settings.zepth_cdn_url
        downloaded = await asyncio.get_event_loop().run_in_executor(
            None,
            download_all_documents,
            token, user_id, submittal_item_id, base_url, work_dir, cdn_url, project_id,
        )

        submittal_docs = downloaded.get("submittal_docs", [])
        reference_docs = downloaded.get("reference_docs", [])

        logger.info("[REVIEW-PIPELINE] Step 2/9: Downloaded %d submittal docs, %d reference docs",
                    len(submittal_docs), len(reference_docs))
        for i, doc in enumerate(submittal_docs):
            logger.info("[REVIEW-PIPELINE]   Submittal Doc[%d]: name='%s', path='%s', type='%s'",
                        i, doc.get("name"), doc.get("local_path"), doc.get("type"))
        for i, doc in enumerate(reference_docs):
            logger.info("[REVIEW-PIPELINE]   Reference Doc[%d]: name='%s', path='%s', type='%s'",
                        i, doc.get("name"), doc.get("local_path"), doc.get("type"))

        if not submittal_docs:
            logger.error("[REVIEW-PIPELINE] ✗ FAILURE: No submittal documents found to review!")
            raise ValueError("No submittal documents found to review")

        # Step 3: Process each submittal document (extract text, tables, vision)
        logger.info("[REVIEW-PIPELINE] Step 3/9: Processing %d submittal documents (text + tables + vision)...",
                    len(submittal_docs))
        all_contexts = []
        upload_ids = []

        for doc in submittal_docs:
            upload_id = generate_upload_id()
            upload_ids.append(upload_id)
            logger.info("[REVIEW-PIPELINE]   Processing submittal doc '%s' → upload_id=%s", doc["name"], upload_id)

            proc_start = time.time()
            await asyncio.get_event_loop().run_in_executor(
                None, process_upload, doc["local_path"], upload_id,
            )
            proc_elapsed = int((time.time() - proc_start) * 1000)

            # Load the cached result and build context
            from backend.services.drawing_processor import load_processing_result
            result = load_processing_result(upload_id)
            if result and result.get("status") == "completed":
                context = build_review_context(result)
                all_contexts.append(f"## Document: {doc['name']}\n{context}")
                logger.info("[REVIEW-PIPELINE]   ✓ Processed '%s': %d pages, %dms, context_length=%d chars",
                            doc["name"], result.get("page_count", 0), proc_elapsed, len(context))
            else:
                status_val = result.get("status", "unknown") if result else "no_result"
                error_val = result.get("error", "N/A") if result else "No result file found"
                logger.error("[REVIEW-PIPELINE]   ✗ FAILED to process '%s': status=%s, error=%s",
                             doc["name"], status_val, error_val)

        logger.info("[REVIEW-PIPELINE] Step 3/9: ✓ Processed %d/%d submittal docs successfully",
                    len(all_contexts), len(submittal_docs))

        # Step 4: Process reference documents for additional context
        logger.info("[REVIEW-PIPELINE] Step 4/9: Processing %d reference documents...", len(reference_docs))
        ref_contexts = []
        ref_upload_ids: list[str] = []
        for doc in reference_docs:
            upload_id = generate_upload_id()
            logger.info("[REVIEW-PIPELINE]   Processing reference doc '%s' → upload_id=%s", doc["name"], upload_id)

            proc_start = time.time()
            await asyncio.get_event_loop().run_in_executor(
                None, process_upload, doc["local_path"], upload_id,
            )
            proc_elapsed = int((time.time() - proc_start) * 1000)

            from backend.services.drawing_processor import load_processing_result
            result = load_processing_result(upload_id)
            if result and result.get("status") == "completed":
                context = build_review_context(result)
                ref_contexts.append(f"## Reference Document: {doc['name']}\n{context}")
                ref_upload_ids.append(upload_id)
                logger.info("[REVIEW-PIPELINE]   ✓ Processed ref '%s': %d pages, %dms, context_length=%d chars",
                            doc["name"], result.get("page_count", 0), proc_elapsed, len(context))
            else:
                status_val = result.get("status", "unknown") if result else "no_result"
                error_val = result.get("error", "N/A") if result else "No result file found"
                logger.error("[REVIEW-PIPELINE]   ✗ FAILED to process ref '%s': status=%s, error=%s",
                             doc["name"], status_val, error_val)

        logger.info("[REVIEW-PIPELINE] Step 4/9: ✓ Processed %d/%d reference docs successfully",
                    len(ref_contexts), len(reference_docs))

        # Step 5: Build the submittal_review agent
        logger.info("[REVIEW-PIPELINE] Step 5/9: Building submittal_review agent...")

        user_auth = UserTokenAuth(
            token=token,
            user_id=int(user_id),
            base_url=base_url,
            client_id=client_id,
            subdomain=settings.zepth_subdomain,
        )

        project_data = fetch_user_projects(user_auth)
        projects = project_data.get("projects", [])
        user_profile = fetch_user_profile(user_auth)
        logger.info("[REVIEW-PIPELINE]   Fetched %d projects, user_profile=%s",
                    len(projects), user_profile.get("name", "N/A") if isinstance(user_profile, dict) else "N/A")

        agent = build_agent(
            agent_type="submittal_review",
            auth=user_auth,
            base_url=base_url,
            llm=llm,
            projects=projects,
            project_id=project_id,
            qdrant_client=qdrant_client,
            user_profile=user_profile,
            project_context=project_data,
            selected_rag_agents=selected_rag_agents,
        )
        logger.info("[REVIEW-PIPELINE] Step 5/9: ✓ Agent built (type=submittal_review, qdrant=%s)",
                    "connected" if qdrant_client else "NOT AVAILABLE")

        # Step 6: Construct the review prompt with extracted content
        logger.info("[REVIEW-PIPELINE] Step 6/9: Constructing review prompt...")
        primary_upload_id = upload_ids[0] if upload_ids else ""
        logger.info("[REVIEW-PIPELINE]   Primary upload_id: %s", primary_upload_id)
        logger.info("[REVIEW-PIPELINE]   All upload_ids: %s", upload_ids)

        prompt_parts = [
            f"[UPLOAD_ID: {primary_upload_id}]",
            "",
            "Please review the following submittal documents against the project specifications.",
            "",
            "=== SUBMITTAL DOCUMENTS (EXTRACTED CONTENT) ===",
            "\n\n".join(all_contexts),
        ]

        if ref_contexts:
            prompt_parts.extend([
                "",
                "=== REFERENCE DOCUMENTS (ADDITIONAL CONTEXT) ===",
                "\n\n".join(ref_contexts),
            ])

        prompt_parts.extend([
            "",
            f"Use upload_id '{primary_upload_id}' when calling get_drawing_extraction and other upload-related tools.",
            "",
            "Generate a complete Submittal Review Report following the standard 8-step workflow.",
        ])

        if selected_rag_agents:
            agent_names = ", ".join(selected_rag_agents)
            prompt_parts.append(f"ONLY search these specification collections: {agent_names}. Do NOT search any other collections.")
        else:
            prompt_parts.append("Search ALL relevant specification collections (mechanical, architectural, electrical, structural, landscape) based on the document discipline.")

        prompt_parts.extend([
            "Cross-reference the submittal content against specifications.",
        ])

        review_prompt = "\n".join(prompt_parts)
        logger.info("[REVIEW-PIPELINE] Step 6/9: ✓ Prompt built (length=%d chars)", len(review_prompt))
        logger.info("[REVIEW-PIPELINE]   Prompt preview (first 500 chars): %s", review_prompt[:500])

        # Step 7: Invoke the agent
        logger.info("[REVIEW-PIPELINE] Step 7/9: Invoking submittal_review agent...")
        agent_start = time.time()
        result = await agent.ainvoke({
            "messages": [HumanMessage(content=review_prompt)]
        })
        agent_elapsed = int((time.time() - agent_start) * 1000)
        logger.info("[REVIEW-PIPELINE] Step 7/9: ✓ Agent completed in %dms", agent_elapsed)

        # Step 8: Extract the review text from agent response
        logger.info("[REVIEW-PIPELINE] Step 8/9: Extracting review text and metadata...")
        result_messages = result.get("messages", [])
        logger.info("[REVIEW-PIPELINE]   Total messages in agent result: %d", len(result_messages))

        # Log all tool calls made by the agent
        tool_call_count = 0
        for msg in result_messages:
            if hasattr(msg, "tool_calls") and msg.tool_calls:
                for tc in msg.tool_calls:
                    name = tc.get("name", "") if isinstance(tc, dict) else getattr(tc, "name", "")
                    args = tc.get("args", {}) if isinstance(tc, dict) else getattr(tc, "args", {})
                    tool_call_count += 1
                    logger.info("[REVIEW-PIPELINE]   Tool Call #%d: %s(%s)",
                                tool_call_count, name, str(args)[:200])
            # Log tool results
            if hasattr(msg, "type") and msg.type == "tool":
                tool_content = msg.content if hasattr(msg, "content") else ""
                content_preview = str(tool_content)[:300] if tool_content else "(empty)"
                tool_name = getattr(msg, "name", "unknown")
                logger.info("[REVIEW-PIPELINE]   Tool Result [%s]: %s", tool_name, content_preview)

        logger.info("[REVIEW-PIPELINE]   Total tool calls made: %d", tool_call_count)

        review_text = ""
        if result_messages:
            last = result_messages[-1]
            review_text = last.content if hasattr(last, "content") else str(last)

        logger.info("[REVIEW-PIPELINE]   Review text length: %d chars", len(review_text))
        logger.info("[REVIEW-PIPELINE]   Review text preview (first 500 chars): %s", review_text[:500])

        # Extract approval status from the review text
        approval_status = _extract_approval_status(review_text)
        logger.info("[REVIEW-PIPELINE]   Extracted approval_status: '%s'", approval_status)

        # Build review_meta from tool calls
        review_meta = _extract_review_meta(result_messages)

        elapsed_ms = int((time.time() - start_time) * 1000)
        review_meta["processing_time_ms"] = elapsed_ms
        review_meta["agent_time_ms"] = agent_elapsed
        review_meta["documents_processed"] = len(submittal_docs)
        review_meta["reference_docs_processed"] = len(reference_docs)
        review_meta["ref_upload_ids"] = ref_upload_ids

        logger.info("[REVIEW-PIPELINE]   Review Meta: RAG searches=%d, spec sections=%d, total chunks=%d",
                    len(review_meta.get("rag_searches", [])),
                    len(review_meta.get("spec_sections_retrieved", [])),
                    review_meta.get("total_chunks_checked", 0))

        for search in review_meta.get("rag_searches", []):
            logger.info("[REVIEW-PIPELINE]     RAG Search: tool=%s, collection=%s, found=%d, top_score=%.4f, sections=%s",
                        search.get("tool"), search.get("collection"), search.get("found", 0),
                        search.get("top_score", 0), search.get("sections", []))

        for sec in review_meta.get("spec_sections_retrieved", []):
            logger.info("[REVIEW-PIPELINE]     Spec Section: tool=%s, collection=%s, section=%s, chunks=%d",
                        sec.get("tool"), sec.get("collection"), sec.get("section_number"), sec.get("chunks", 0))

        logger.info("[REVIEW-PIPELINE] Step 8/9: ✓ Extraction complete")

        # Step 9: Save review to Zepth DB
        # Merge drawing extraction metadata if upload_id was provided by frontend
        if upload_id:
            logger.info("[REVIEW-PIPELINE] Step 8b/9: Loading extraction metadata for upload_id=%s", upload_id)
            from backend.services.drawing_processor import load_processing_result
            extraction_result = load_processing_result(upload_id)
            if extraction_result and extraction_result.get("status") == "completed":
                review_meta["extraction"] = {
                    "upload_id": extraction_result.get("upload_id", upload_id),
                    "filename": extraction_result.get("filename", ""),
                    "page_count": extraction_result.get("page_count", 0),
                    "vision_pages_count": len(extraction_result.get("vision_analyses", [])),
                    "tables_count": len(extraction_result.get("tables", [])),
                    "processing_time_ms": extraction_result.get("processing_time_ms", 0),
                }
                logger.info(
                    "[REVIEW-PIPELINE] Step 8b/9: ✓ Extraction metadata loaded: pages=%d, vision=%d, tables=%d",
                    review_meta["extraction"]["page_count"],
                    review_meta["extraction"]["vision_pages_count"],
                    review_meta["extraction"]["tables_count"],
                )
            else:
                logger.warning(
                    "[REVIEW-PIPELINE] Step 8b/9: ✗ Could not load extraction for upload_id=%s (result=%s)",
                    upload_id,
                    extraction_result.get("status") if extraction_result else "not_found",
                )

        logger.info("[REVIEW-PIPELINE] Step 9/9: Saving AI review to Zepth DB...")
        save_ai_review(
            token=token,
            submittal_item_id=submittal_item_id,
            review_text=review_text,
            approval_status=approval_status,
            base_url=base_url,
            review_meta=review_meta,
        )
        logger.info("[REVIEW-PIPELINE] Step 9/9: ✓ Review saved to DB")

        # Clean up temp files
        try:
            shutil.rmtree(work_dir, ignore_errors=True)
            logger.info("[REVIEW-PIPELINE] Cleaned up work_dir: %s", work_dir)
        except Exception:
            pass

        logger.info("=" * 80)
        logger.info("[REVIEW-PIPELINE] ============ REVIEW COMPLETED ============")
        logger.info("[REVIEW-PIPELINE] Submittal: %d | Status: %s | Time: %dms (%.1fs)",
                    submittal_item_id, approval_status, elapsed_ms, elapsed_ms / 1000)
        logger.info("[REVIEW-PIPELINE] Docs processed: %d submittal + %d reference",
                    len(submittal_docs), len(reference_docs))
        logger.info("[REVIEW-PIPELINE] Agent tool calls: %d | RAG searches: %d | Chunks checked: %d",
                    tool_call_count, len(review_meta.get("rag_searches", [])),
                    review_meta.get("total_chunks_checked", 0))
        logger.info("=" * 80)

        return {
            "submittal_item_id": submittal_item_id,
            "status": "completed",
            "approval_status": approval_status,
            "processing_time_ms": elapsed_ms,
        }

    except Exception as e:
        elapsed_ms = int((time.time() - start_time) * 1000)

        logger.error("=" * 80)
        logger.error("[REVIEW-PIPELINE] ============ REVIEW FAILED ============")
        logger.error("[REVIEW-PIPELINE] Submittal: %d", submittal_item_id)
        logger.error("[REVIEW-PIPELINE] Error Type: %s", type(e).__name__)
        logger.error("[REVIEW-PIPELINE] Error Message: %s", str(e))
        logger.error("[REVIEW-PIPELINE] Time before failure: %dms (%.1fs)", elapsed_ms, elapsed_ms / 1000)
        logger.exception("[REVIEW-PIPELINE] Full traceback:")
        logger.error("=" * 80)

        # Update status to "failed" in Zepth DB
        try:
            update_ai_review_status(
                token=token,
                submittal_item_id=submittal_item_id,
                project_id=project_id,
                status="failed",
                base_url=base_url,
                error_message=f"{type(e).__name__}: {str(e)}"[:500],
            )
            logger.info("[REVIEW-PIPELINE] ✓ Error status saved to DB")
        except Exception as save_err:
            logger.exception("[REVIEW-PIPELINE] ✗ ALSO FAILED to save error status: %s", save_err)

        return {
            "submittal_item_id": submittal_item_id,
            "status": "failed",
            "error": str(e),
            "processing_time_ms": elapsed_ms,
        }


def _extract_approval_status(review_text: str) -> str:
    """Extract the approval recommendation from the review text."""
    text_upper = review_text.upper()

    # Check for explicit approval statuses (order matters — most specific first)
    if "REVISE AND RESUBMIT" in text_upper:
        return "REVISE AND RESUBMIT"
    if "APPROVED AS NOTED" in text_upper:
        return "APPROVED AS NOTED"
    if "REJECTED" in text_upper:
        return "REJECTED"
    if "APPROVED" in text_upper:
        return "APPROVED"

    return "REVISE AND RESUBMIT"  # Default conservative recommendation


def _extract_review_meta(messages: list) -> dict[str, Any]:
    """Extract review metadata from agent tool call messages."""
    meta: dict[str, Any] = {
        "rag_searches": [],
        "spec_sections_retrieved": [],
        "total_chunks_checked": 0,
    }

    _SEARCH_TOOLS = {
        "search_mechanical_spec": "mechanical_spec",
        "search_architectural_spec": "architectural_spec",
        "search_electrical_spec": "electrical_spec",
        "search_structure_spec": "ts_structure",
        "search_landscape_spec": "ts_landscape",
    }
    _SECTION_TOOLS = {
        "get_spec_by_section": "mechanical_spec",
        "get_arch_spec_by_section": "architectural_spec",
        "get_elec_spec_by_section": "electrical_spec",
        "get_structure_spec_by_section": "ts_structure",
        "get_landscape_spec_by_section": "ts_landscape",
    }

    pending_tool_names: dict[str, str] = {}

    for msg in messages:
        # Track tool call IDs to names
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            for tc in msg.tool_calls:
                name = tc.get("name", "") if isinstance(tc, dict) else getattr(tc, "name", "")
                tc_id = tc.get("id", "") if isinstance(tc, dict) else getattr(tc, "id", "")
                if tc_id:
                    pending_tool_names[tc_id] = name

        # Parse tool results
        if hasattr(msg, "type") and msg.type == "tool":
            content = msg.content if hasattr(msg, "content") else ""
            tool_call_id = getattr(msg, "tool_call_id", "")
            tool_name = pending_tool_names.get(tool_call_id, "")

            tool_data = None
            if isinstance(content, str):
                try:
                    tool_data = json.loads(content)
                except (json.JSONDecodeError, TypeError, ValueError):
                    pass
            elif isinstance(content, dict):
                tool_data = content

            if not isinstance(tool_data, dict) or "error" in tool_data:
                continue

            if tool_name in _SEARCH_TOOLS and "found" in tool_data:
                results = tool_data.get("results", [])
                scores = [r.get("score", 0) for r in results if r.get("score")]
                sections = list({r.get("section_number") for r in results if r.get("section_number")})
                meta["rag_searches"].append({
                    "tool": tool_name,
                    "collection": _SEARCH_TOOLS[tool_name],
                    "found": tool_data.get("found", 0),
                    "top_score": round(max(scores), 4) if scores else 0,
                    "sections": sections,
                })

            elif tool_name in _SECTION_TOOLS and "found" in tool_data:
                meta["spec_sections_retrieved"].append({
                    "tool": tool_name,
                    "collection": _SECTION_TOOLS[tool_name],
                    "section_number": tool_data.get("section_number", ""),
                    "chunks": tool_data.get("found", 0),
                })

    meta["total_chunks_checked"] = (
        sum(s.get("found", 0) for s in meta["rag_searches"])
        + sum(s.get("chunks", 0) for s in meta["spec_sections_retrieved"])
    )

    return meta
