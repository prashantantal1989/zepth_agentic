from __future__ import annotations

import logging
import shutil
from typing import Optional
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, UploadFile, File, Form
from langchain_core.messages import AIMessage, HumanMessage

from backend.agent.registry import build_agent, list_agents
from backend.supervisor.nodes.invoke import _ANALYSIS_SUFFIX, _CHART_KEYWORDS
from backend.api.models import (
    AgentChatRequest,
    AgentListResponse,
    AnnotateUploadRequest,
    AnnotateUploadResponse,
    BulkAnnotationStatusRequest,
    ChatResponse,
    DailyReportRequest,
    DailyReportResponse,
    DrawingReviewJobResponse,
    DrawingReviewTriggerRequest,
    DrawingReviewTriggerResponse,
    DrawingStatusResponse,
    DrawingUploadResponse,
    GeminiAnnotationTriggerRequest,
    GeminiAnnotationTriggerResponse,
    HealthResponse,
    KPIRequest,
    KPIResponse,
    SubmittalReviewTriggerRequest,
    SubmittalReviewTriggerResponse,
    RFIReviewTriggerRequest,
    RFIReviewTriggerResponse,
    SupervisorChatRequest,
    SupervisorChatResponse,
    UpdateAnnotationStatusRequest,
)
from backend.auth.user_token import UserTokenAuth
from backend.config import get_settings
from backend.services.daily_report import generate_daily_report, get_cached_report
from backend.tools.analysis_report import get_cached_report as get_cached_analysis_report
from backend.utils.chart_parser import extract_charts, extract_draft
from backend.services.kpi import compute_dashboard_kpis
from backend.services.projects import fetch_user_projects
from backend.services.user_profile import fetch_user_profile
from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")

# ── List-tool normalizer config ────────────────────────────────────────────────
# Maps tool function names to their record_list_artifact normalization config.
# When a ToolMessage from one of these tools is detected in the agent response,
# its records are normalized into a generic record_list artifact for the frontend
# to render as a clickable list with navigation links.
_LIST_TOOL_NORMALIZERS: dict = {
    "get_core_inspections_list": {
        "module": "inspection", "label": "Inspections", "base_route": "/inspections",
        "records_key": "inspections", "id_key": "id",
        "ref_fn": lambda r: r.get("inspection_type") and f"INS-{r['id']}" or f"INS-{r.get('id','')}",
        "title_fn": lambda r: r.get("title", ""),
        "status_fn": lambda r: r.get("status", ""),
        "badge_fn": lambda r: r.get("priority") or r.get("result") or "",
        "meta_fn": lambda r: [r.get("inspection_type"), r.get("inspection_date")],
    },
    "get_core_ncr_list": {
        "module": "ncr", "label": "NCRs", "base_route": "/ncr",
        "records_key": "ncrs", "id_key": "id",
        "ref_fn": lambda r: r.get("ncr_number") or f"NCR-{r.get('id','')}",
        "title_fn": lambda r: r.get("title", ""),
        "status_fn": lambda r: r.get("status", ""),
        "badge_fn": lambda r: r.get("severity") or "",
        "meta_fn": lambda r: [r.get("raised_by"), r.get("raised_date")],
    },
    "get_core_rfi_list": {
        "module": "rfi", "label": "RFIs", "base_route": "/rfis",
        "records_key": "rfis", "id_key": "id",
        "ref_fn": lambda r: r.get("reference_no") or f"RFI-{r.get('id','')}",
        "title_fn": lambda r: r.get("title", ""),
        "status_fn": lambda r: r.get("status", ""),
        "badge_fn": lambda r: r.get("priority") or "",
        "meta_fn": lambda r: [r.get("due_date")],
    },
    "get_core_approval_list": {
        "module": "approval", "label": "Authority Approvals", "base_route": "/approvals",
        "records_key": "approvals", "id_key": "id",
        "ref_fn": lambda r: r.get("reference_number") or f"AA-{r.get('id','')}",
        "title_fn": lambda r: r.get("authority_name") or r.get("approval_type") or "",
        "status_fn": lambda r: r.get("status", ""),
        "badge_fn": lambda r: r.get("priority") or "",
        "meta_fn": lambda r: [r.get("approval_type"), r.get("submission_date")],
    },
    "get_core_meeting_list": {
        "module": "meeting", "label": "Meetings", "base_route": "/meetings",
        "records_key": "meetings", "id_key": "id",
        "ref_fn": lambda r: r.get("reference_number") or f"MTG-{r.get('id','')}",
        "title_fn": lambda r: r.get("title", ""),
        "status_fn": lambda r: r.get("status", ""),
        "badge_fn": lambda r: "",
        "meta_fn": lambda r: [r.get("meeting_date"), r.get("location")],
    },
    "get_core_safety_violations_list": {
        "module": "safety_violation", "label": "Safety Violations", "base_route": "/safety-violations",
        "records_key": "safety_violations", "id_key": "id",
        "ref_fn": lambda r: r.get("reference_number") or f"SV-{r.get('id','')}",
        "title_fn": lambda r: r.get("subject") or r.get("title") or "",
        "status_fn": lambda r: r.get("status", ""),
        "badge_fn": lambda r: r.get("severity") or "",
        "meta_fn": lambda r: [r.get("report_date")],
    },
    "get_core_site_instructions_list": {
        "module": "site_instruction", "label": "Site Instructions", "base_route": "/site-instructions",
        "records_key": "site_instructions", "id_key": "id",
        "ref_fn": lambda r: r.get("reference_number") or f"SI-{r.get('id','')}",
        "title_fn": lambda r: r.get("subject") or r.get("title") or "",
        "status_fn": lambda r: r.get("status", ""),
        "badge_fn": lambda r: r.get("severity") or "",
        "meta_fn": lambda r: [r.get("instruction_date")],
    },
    "get_core_site_observations_list": {
        "module": "site_observation", "label": "Site Observations", "base_route": "/site-observations",
        "records_key": "site_observations", "id_key": "id",
        "ref_fn": lambda r: r.get("reference_number") or f"SO-{r.get('id','')}",
        "title_fn": lambda r: r.get("subject") or r.get("title") or "",
        "status_fn": lambda r: r.get("status", ""),
        "badge_fn": lambda r: r.get("priority") or "",
        "meta_fn": lambda r: [r.get("report_date"), r.get("due_date")],
    },
    "get_core_material_inspections_list": {
        "module": "material_inspection", "label": "Material Inspections", "base_route": "/material-inspections",
        "records_key": "material_inspections", "id_key": "internal_id",
        "ref_fn": lambda r: r.get("reference_number") or f"MI-{r.get('internal_id','')}",
        "title_fn": lambda r: r.get("material") or r.get("material_description") or "",
        "status_fn": lambda r: r.get("status") or r.get("mir_status") or "",
        "badge_fn": lambda r: r.get("inspection_result") or "",
        "meta_fn": lambda r: [r.get("material_category")],
    },
    "get_core_incidents_list": {
        "module": "incident", "label": "Incidents", "base_route": "/incidents",
        "records_key": "incidents", "id_key": "internal_id",
        "ref_fn": lambda r: r.get("reference_number") or f"INC-{r.get('internal_id','')}",
        "title_fn": lambda r: r.get("title") or r.get("incident_type") or "",
        "status_fn": lambda r: r.get("status", ""),
        "badge_fn": lambda r: r.get("severity") or "",
        "meta_fn": lambda r: [r.get("incident_type"), r.get("incident_date")],
    },
    "get_core_toolbox_meetings_list": {
        "module": "toolbox_meeting", "label": "Toolbox Meetings", "base_route": "/toolbox",
        "records_key": "toolbox_meetings", "id_key": "id",
        "ref_fn": lambda r: f"TBM-{r.get('id','')}",
        "title_fn": lambda r: r.get("title") or r.get("topic") or "",
        "status_fn": lambda r: "",
        "badge_fn": lambda r: "",
        "meta_fn": lambda r: [r.get("date"), r.get("conducted_by")],
    },
    "get_core_hse_audits_list": {
        "module": "hse_audit", "label": "HSE Audits", "base_route": "/hse-audits",
        "records_key": "hse_audits", "id_key": "id",
        "ref_fn": lambda r: r.get("reference_number") or f"HSE-{r.get('id','')}",
        "title_fn": lambda r: r.get("audit_type") or r.get("auditor_name") or "",
        "status_fn": lambda r: r.get("status", ""),
        "badge_fn": lambda r: r.get("priority") or "",
        "meta_fn": lambda r: [r.get("audit_date"), r.get("auditor_name")],
    },
    "get_core_activities_list": {
        "module": "activity", "label": "Activities", "base_route": "/activities",
        "records_key": "activities", "id_key": "id",
        "ref_fn": lambda r: f"ACT-{r.get('id','')}",
        "title_fn": lambda r: r.get("activity_name") or "",
        "status_fn": lambda r: r.get("status", ""),
        "badge_fn": lambda r: f"{r.get('progress', 0)}%" if r.get("progress") is not None else "",
        "meta_fn": lambda r: [r.get("category"), r.get("start_date")],
    },
    "get_core_issues_list": {
        "module": "issue", "label": "Issues", "base_route": "/issues",
        "records_key": "issues", "id_key": "id",
        "ref_fn": lambda r: r.get("reference_id") or f"ISS-{r.get('id','')}",
        "title_fn": lambda r: r.get("title") or "",
        "status_fn": lambda r: r.get("status", ""),
        "badge_fn": lambda r: r.get("priority") or "",
        "meta_fn": lambda r: [r.get("due_date")],
    },
}


@router.get("/agents", response_model=AgentListResponse)
async def get_agents():
    """Return the list of available agents for the frontend dropdown."""
    return AgentListResponse(agents=list_agents())


@router.get("/health", response_model=HealthResponse)
async def health(request: Request):
    return HealthResponse(status="ok")


@router.post("/kpis/{project_id}", response_model=KPIResponse)
async def get_kpis(project_id: int, body: KPIRequest, request: Request):
    base_url = request.app.state.base_url
    settings = get_settings()

    user_auth = UserTokenAuth(
        token=body.token,
        user_id=int(body.user_id),
        base_url=base_url,
        client_id=body.client_id,
        subdomain=settings.zepth_subdomain,
    )

    try:
        result = compute_dashboard_kpis(user_auth, base_url, project_id)
        return KPIResponse(**result)
    except Exception as exc:
        logger.exception("KPI computation failed")
        raise HTTPException(
            status_code=500,
            detail="Sorry, something went wrong while computing KPIs. Please try again later.",
        )


@router.post("/agent/chat", response_model=ChatResponse)
async def agent_chat(body: AgentChatRequest, request: Request):
    """Chat endpoint that uses the calling user's own Zepth JWT token.

    This is the endpoint called by the React frontend. Each request carries the
    user's token so the agent queries data the user has access to.
    """
    llm = request.app.state.llm
    settings = get_settings()

    # Determine platform and select the correct API base URL
    _NEW_PLATFORM_PREFIXES = ("core_", "edge_", "vec_")
    _RAG_AGENT_IDS = {
        "fidic_contract", "dubai_building_code", "green_building", "osh_code",
        "mechanical_spec", "architectural_spec", "electrical_spec",
        "ts_landscape", "ts_structure", "submittal_review", "rfi_review",
    }
    _is_new_platform = body.agent_type.startswith(_NEW_PLATFORM_PREFIXES)
    _is_rag = body.agent_type in _RAG_AGENT_IDS
    _is_legacy_zepth = not _is_new_platform and not _is_rag

    if _is_new_platform:
        base_url = request.app.state.core_base_url  # Zepth Core Express :4000/api
    else:
        base_url = request.app.state.base_url       # legacy PHP / Zepth SaaS API (or unused for RAG)

    # Build per-request auth from the user's token
    user_auth = UserTokenAuth(
        token=body.token,
        user_id=int(body.user_id),
        base_url=base_url,
        client_id=body.client_id,
        subdomain=settings.zepth_subdomain,
    )

    # Validate agent_type
    try:

        if _is_legacy_zepth:
            project_data = fetch_user_projects(user_auth)
            projects = project_data.get("projects", [])
            user_profile = fetch_user_profile(user_auth)
        else:
            # For new-platform agents (core_*, vec_*, edge_*) and RAG agents
            # skip the legacy PHP API. Fetch project name from Core API if available.
            project_name = f"Project {body.project_id}"
            project_code = ""
            if _is_new_platform and body.project_id:
                try:
                    proj_raw = safe_request(
                        "POST", f"{base_url}/projects/projectdetails",
                        headers=user_auth.get_auth_headers(),
                        json={"token": user_auth.get_valid_token(), "user_id": str(body.user_id), "project_id": int(body.project_id)},
                        context="fetching core project name",
                    )
                    proj_data = proj_raw.get("data", {}) if isinstance(proj_raw, dict) else {}
                    if isinstance(proj_data, list) and proj_data:
                        proj_data = proj_data[0]
                    if isinstance(proj_data, dict):
                        fetched_name = proj_data.get("name") or proj_data.get("project_name")
                        if fetched_name:
                            project_name = fetched_name
                        project_code = proj_data.get("code", "")
                except Exception:
                    pass  # fall back to "Project {id}"

            projects = [{
                "project_id": body.project_id,
                "project_name": project_name,
                "project_code": project_code,
            }]
            project_data = {"projects": projects}
            # Minimal user profile — user_id is known from the token
            user_profile = {
                "user_id": int(body.user_id),
                "first_name": "",
                "last_name": "",
                "email": "",
            }

        logger.info(
            "Fetched %d projects for agent prompt (user=%s, client=%s, agent=%s)",
            len(projects), body.user_id, body.client_id, body.agent_type,
        )

        # Build agent from registry (tools + prompt + LLM)
        agent = build_agent(
            agent_type=body.agent_type,
            auth=user_auth,
            base_url=base_url,
            llm=llm,
            projects=projects,
            project_id=body.project_id,
            qdrant_client=getattr(request.app.state, "qdrant_client", None),
            user_profile=user_profile,
            project_context=project_data,
        )
    except KeyError:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown agent_type: {body.agent_type!r}",
        )

    # Build LangChain messages from history + current query
    messages = []
    for entry in body.history:
        if isinstance(entry, dict):
            role = entry.get("role", "")
            content = entry.get("content", "")
        else:
            continue
        if role == "user":
            messages.append(HumanMessage(content=content))
        elif role == "assistant":
            messages.append(AIMessage(content=content))
    effective_query = body.query
    if body.analysis_mode or any(kw in body.query.lower() for kw in _CHART_KEYWORDS):
        effective_query = body.query + _ANALYSIS_SUFFIX
    # Inject upload_id context for submittal_review agent
    if body.upload_id and body.agent_type == "submittal_review":
        effective_query = (
            f"[UPLOAD_ID: {body.upload_id}]\n\n{effective_query}\n\n"
            f"Use upload_id '{body.upload_id}' when calling get_drawing_extraction "
            f"and other upload-related tools."
        )
    # Inject reference document context for submittal_review agent
    if body.reference_upload_id and body.agent_type == "submittal_review":
        effective_query = (
            f"{effective_query}\n\n"
            f"[REFERENCE_DOCUMENT_UPLOAD_ID: {body.reference_upload_id}]\n"
            f"A reference document has also been uploaded. Call get_drawing_extraction('{body.reference_upload_id}') "
            f"to load the reference document content and use it as the reference drawing for the three-way "
            f"cross-reference (submittal vs specification vs reference document)."
        )
    messages.append(HumanMessage(content=effective_query))

    try:
        result = await agent.ainvoke({"messages": messages})

        result_messages = result.get("messages", [])
        response_text = ""
        tool_calls = []
        report_payload = None
        # Generic artifacts list — currently populated from photo/folder tool
        # results. Frontend renders these alongside the text reply.
        artifacts: list[dict] = []
        _ARTIFACT_TYPES = {
            "photo_gallery_artifact": "photo_gallery",
            "folder_list_artifact": "folder_list",
            "issue_list_artifact": "issue_list",
            "worker_attendance_artifact": "worker_attendance",
            "timecard_list_artifact": "timecard_list",
            "daily_report_list_artifact": "daily_report_list",
            "transmittal_list_artifact": "transmittal_list",
            "document_list_artifact": "document_list",
        }

        # Track tool results for submittal_review review_meta
        review_meta_extraction = None
        review_meta_rag_searches: list[dict] = []
        review_meta_spec_sections: list[dict] = []

        # Track which tool each ToolMessage belongs to
        pending_tool_names: dict[str, str] = {}  # tool_call_id -> tool_name

        for msg in result_messages:
            if hasattr(msg, "tool_calls") and msg.tool_calls:
                for tc in msg.tool_calls:
                    name = tc.get("name", "") if isinstance(tc, dict) else getattr(tc, "name", "")
                    args = tc.get("args", {}) if isinstance(tc, dict) else getattr(tc, "args", {})
                    tc_id = tc.get("id", "") if isinstance(tc, dict) else getattr(tc, "id", "")
                    tool_calls.append({"tool": name, "params": args})
                    if tc_id:
                        pending_tool_names[tc_id] = name

            # Check ToolMessages for analysis report results + review_meta
            if hasattr(msg, "type") and msg.type == "tool":
                content = msg.content if hasattr(msg, "content") else ""
                tool_call_id = getattr(msg, "tool_call_id", "")
                tool_name = pending_tool_names.get(tool_call_id, getattr(msg, "name", ""))

                # Parse tool result content
                import json as _json
                tool_data = None
                if isinstance(content, str):
                    if '"type": "analysis_report"' in content:
                        try:
                            tool_result = _json.loads(content)
                            if tool_result.get("type") == "analysis_report" and tool_result.get("report_id"):
                                cached = get_cached_analysis_report(tool_result["report_id"])
                                if cached:
                                    report_payload = cached
                        except (_json.JSONDecodeError, TypeError):
                            pass
                    # Try to parse as JSON for review_meta extraction
                    try:
                        tool_data = _json.loads(content)
                    except (_json.JSONDecodeError, TypeError, ValueError):
                        pass
                elif isinstance(content, dict):
                    tool_data = content
                    if content.get("type") == "analysis_report":
                        report_id = content.get("report_id")
                        if report_id:
                            cached = get_cached_analysis_report(report_id)
                            if cached:
                                report_payload = cached

                # Lift photo / folder / list tool results into top-level artifacts so
                # the frontend renders thumbnails / folder cards / clickable rows.
                if isinstance(tool_data, dict):
                    raw_type = tool_data.get("type")
                    artifact_type = _ARTIFACT_TYPES.get(raw_type)
                    if artifact_type:
                        artifact = {k: v for k, v in tool_data.items() if k != "type"}
                        artifact["artifact_type"] = artifact_type
                        artifacts.append(artifact)
                    elif tool_name in _LIST_TOOL_NORMALIZERS:
                        # Normalize known list tools into a generic record_list artifact
                        cfg = _LIST_TOOL_NORMALIZERS[tool_name]
                        raw_records = tool_data.get(cfg["records_key"], [])
                        if isinstance(raw_records, list) and raw_records:
                            normalized = []
                            for r in raw_records:
                                nav_id = r.get(cfg.get("id_key", "id"))
                                if nav_id is None:
                                    nav_id = r.get("internal_id")
                                if nav_id is None:
                                    continue
                                normalized.append({
                                    "id": nav_id,
                                    "ref": cfg["ref_fn"](r),
                                    "title": cfg["title_fn"](r),
                                    "status": cfg["status_fn"](r),
                                    "badge": cfg["badge_fn"](r),
                                    "meta": [m for m in cfg["meta_fn"](r) if m],
                                })
                            if normalized:
                                artifacts.append({
                                    "artifact_type": "record_list",
                                    "module": cfg["module"],
                                    "label": cfg["label"],
                                    "base_route": cfg["base_route"],
                                    "total": tool_data.get("total", len(normalized)),
                                    "page": tool_data.get("page", 0),
                                    "page_size": tool_data.get("page_size", 20),
                                    "records": normalized,
                                })

                # Extract review_meta from submittal_review tool results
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
                if body.agent_type == "submittal_review" and isinstance(tool_data, dict) and "error" not in tool_data:
                    if tool_name == "get_drawing_extraction" and tool_data.get("filename"):
                        ctx = tool_data.get("extraction_context", "")
                        tables_count = ctx.count("### Table on Page") if isinstance(ctx, str) else 0
                        review_meta_extraction = {
                            "upload_id": tool_data.get("upload_id"),
                            "filename": tool_data.get("filename"),
                            "page_count": tool_data.get("page_count", 0),
                            "processing_time_ms": tool_data.get("processing_time_ms", 0),
                            "tables_count": tables_count,
                            "vision_pages_count": min(tool_data.get("page_count", 0), 10),
                        }
                    elif tool_name in _SEARCH_TOOLS and "found" in tool_data:
                        results = tool_data.get("results", [])
                        scores = [r.get("score", 0) for r in results if r.get("score")]
                        sections = list({r.get("section_number") for r in results if r.get("section_number")})
                        search_query = next(
                            (tc["params"].get("query", "") for tc in tool_calls if tc["tool"] == tool_name), ""
                        )
                        review_meta_rag_searches.append({
                            "tool": tool_name,
                            "collection": _SEARCH_TOOLS[tool_name],
                            "query": search_query,
                            "found": tool_data.get("found", 0),
                            "top_score": round(max(scores), 4) if scores else 0,
                            "sections": sections,
                        })
                    elif tool_name in _SECTION_TOOLS and "found" in tool_data:
                        review_meta_spec_sections.append({
                            "tool": tool_name,
                            "collection": _SECTION_TOOLS[tool_name],
                            "section_number": tool_data.get("section_number", ""),
                            "chunks": tool_data.get("found", 0),
                        })

        if result_messages:
            last = result_messages[-1]
            response_text = last.content if hasattr(last, "content") else str(last)

        cleaned_text, charts = extract_charts(response_text)
        cleaned_text, draft_data = extract_draft(cleaned_text)
        resp: dict = {"text": cleaned_text, "tool_calls": tool_calls}
        if charts:
            resp["charts"] = charts
        if report_payload:
            resp["report"] = report_payload
        if draft_data:
            resp["draft_data"] = draft_data
        if artifacts:
            resp["artifacts"] = artifacts

        # Attach review_meta for submittal_review agent
        if body.agent_type == "submittal_review" and review_meta_extraction:
            total_chunks = sum(s.get("found", 0) for s in review_meta_rag_searches) + \
                           sum(s.get("chunks", 0) for s in review_meta_spec_sections)
            resp["review_meta"] = {
                "extraction": review_meta_extraction,
                "rag_searches": review_meta_rag_searches,
                "spec_sections_retrieved": review_meta_spec_sections,
                "total_chunks_checked": total_chunks,
            }

        return ChatResponse(
            agent=body.agent_type,
            mode="qa",
            project_id=body.project_id,
            query=body.query,
            response=resp,
        )
    except Exception as exc:
        logger.exception("Agent chat invocation failed (agent=%s)", body.agent_type)
        raise HTTPException(
            status_code=500,
            detail="Sorry, something went wrong while processing your request. Please try rephrasing your question or try again later.",
        )


@router.post("/supervisor/chat", response_model=SupervisorChatResponse)
async def supervisor_chat(body: SupervisorChatRequest, request: Request):
    """Supervisor endpoint — single entry point that orchestrates all agents.

    Decomposes complex queries across multiple agents, executes them in parallel,
    and synthesizes unified responses. No agent_type needed — the supervisor routes
    automatically based on the query.
    """
    import time as _time

    from backend.supervisor.graph import build_supervisor_graph

    base_url = request.app.state.base_url
    llm = request.app.state.llm
    settings = get_settings()
    start_ms = int(_time.time() * 1000)

    # Build per-request auth from the user's token
    user_auth = UserTokenAuth(
        token=body.token,
        user_id=int(body.user_id),
        base_url=base_url,
        client_id=body.client_id,
        subdomain=settings.zepth_subdomain,
    )

    try:
        project_data = fetch_user_projects(user_auth)
        projects = project_data.get("projects", [])
        user_profile = fetch_user_profile(user_auth)
        logger.info(
            "Supervisor: fetched %d projects (user=%s, client=%s)",
            len(projects), body.user_id, body.client_id,
        )
    except Exception:
        logger.warning("PHP API unavailable; running supervisor without project context")
        project_data, projects, user_profile = {}, [], {}

    # Build conversation history
    messages = []
    for entry in body.history:
        if isinstance(entry, dict):
            role = entry.get("role", "")
            content = entry.get("content", "")
        else:
            continue
        if role == "user":
            messages.append(HumanMessage(content=content))
        elif role == "assistant":
            messages.append(AIMessage(content=content))
    messages.append(HumanMessage(content=body.query))

    # Build and invoke supervisor graph
    try:
        supervisor_graph = build_supervisor_graph()

        initial_state = {
            "user_id": body.user_id,
            "project_id": body.project_id,
            "auth": user_auth,
            "base_url": base_url,
            "core_base_url": getattr(request.app.state, "core_base_url", ""),
            "agent_filter_prefix": "core_" if body.platform == "core" else None,
            "llm": llm,
            "projects": projects,
            "project_context": project_data,
            "user_profile": user_profile,
            "qdrant_client": getattr(request.app.state, "qdrant_client", None),
            "messages": messages,
            "user_query": body.query,
            "intent": None,
            "query_plan": None,
            "target_agents": [],
            "parallel_queries": [],
            "analysis_mode": body.analysis_mode,
            "agent_responses": {},
            "agent_errors": {},
            "pending_followups": [],
            "followup_count": 0,
            "synthesis": None,
            "citations": [],
            "confidence": None,
            "execution_time_ms": 0,
        }

        result = await supervisor_graph.ainvoke(initial_state)

        elapsed_ms = int(_time.time() * 1000) - start_ms

        # Extract response text from final messages
        result_messages = result.get("messages", [])
        response_text = ""
        if result_messages:
            last = result_messages[-1]
            response_text = last.content if hasattr(last, "content") else str(last)

        cleaned_text, charts = extract_charts(response_text)
        cleaned_text, draft_data = extract_draft(cleaned_text)
        resp: dict = {"text": cleaned_text}
        if charts:
            resp["charts"] = charts
        if draft_data:
            resp["draft_data"] = draft_data

        return SupervisorChatResponse(
            project_id=body.project_id,
            query=body.query,
            response=resp,
            confidence=result.get("confidence"),
            agents_consulted=result.get("target_agents", []),
            citations=result.get("citations", []),
            query_plan=result.get("query_plan"),
            errors=result.get("agent_errors", {}),
            execution_time_ms=elapsed_ms,
        )
    except Exception as exc:
        logger.exception("Supervisor chat invocation failed")
        raise HTTPException(
            status_code=500,
            detail="Sorry, something went wrong while processing your request. Please try rephrasing your question or try again later.",
        )


@router.post("/daily-report/{project_id}", response_model=DailyReportResponse)
async def get_daily_report(project_id: int, body: DailyReportRequest, request: Request):
    """Return cached daily report if available, otherwise generate a fresh one using user auth."""
    cached = get_cached_report(project_id)
    if cached:
        return DailyReportResponse(**cached)

    base_url = request.app.state.base_url
    llm = request.app.state.llm
    settings = get_settings()

    user_auth = UserTokenAuth(
        token=body.token,
        user_id=int(body.user_id),
        base_url=base_url,
        client_id=body.client_id,
        subdomain=settings.zepth_subdomain,
    )

    try:
        report = generate_daily_report(user_auth, base_url, project_id, llm)
        return DailyReportResponse(**report)
    except Exception as exc:
        logger.exception("Daily report generation failed")
        raise HTTPException(
            status_code=500,
            detail="Sorry, something went wrong while generating the daily report. Please try again later.",
        )


# ── Drawing Upload Endpoints ──────────────────────────────────────────────────


@router.post("/drawing/upload", response_model=DrawingUploadResponse)
async def upload_drawing(
    request: Request,
    file: UploadFile = File(...),
    project_id: str = Form(""),
):
    """Upload a PDF drawing/document for extraction and review.

    Saves the file, runs the extraction pipeline, and returns an upload_id
    that can be used with the submittal_review agent.
    """
    from backend.services.drawing_processor import (
        generate_upload_id,
        get_upload_dir,
        load_processing_result,
        process_upload,
    )

    settings = get_settings()

    # Validate file type
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided.")
    suffix = Path(file.filename).suffix.lower()
    _IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}
    if suffix not in (".pdf", *_IMAGE_SUFFIXES):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {suffix}. Supported types: PDF, PNG, JPG.",
        )

    # Validate file size
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    contents = await file.read()
    if len(contents) > max_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Maximum size is {settings.max_upload_size_mb}MB.",
        )

    # Save file
    upload_id = generate_upload_id()
    upload_dir = get_upload_dir(upload_id)
    file_path = upload_dir / file.filename
    with open(file_path, "wb") as f:
        f.write(contents)

    logger.info("Saved upload %s: %s (%d bytes)", upload_id, file.filename, len(contents))

    # Convert image files to single-page PDF so the entire pipeline can process them uniformly
    if suffix in _IMAGE_SUFFIXES:
        from backend.services.drawing_processor import image_to_pdf
        file_path = image_to_pdf(file_path, upload_dir)
        logger.info("Converted image upload %s → PDF for processing", upload_id)

    # Run extraction pipeline in a background thread — return immediately so the
    # HTTP request doesn't timeout on large drawings (12-tile vision analysis can
    # take 5–7 minutes). Frontend polls /drawing/upload/{id}/status until ready.
    import threading
    thread = threading.Thread(target=process_upload, args=(str(file_path), upload_id), daemon=True)
    thread.start()
    status = "processing"

    return DrawingUploadResponse(
        upload_id=upload_id,
        status=status,
        filename=file.filename,
    )


@router.get("/drawing/upload/{upload_id}/status", response_model=DrawingStatusResponse)
async def get_upload_status(upload_id: str):
    """Check the processing status of an uploaded drawing."""
    from backend.services.drawing_processor import load_processing_result

    result = load_processing_result(upload_id)
    if not result:
        return DrawingStatusResponse(
            upload_id=upload_id,
            status="processing",
        )

    return DrawingStatusResponse(
        upload_id=upload_id,
        status=result.get("status", "unknown"),
        filename=result.get("filename"),
        page_count=result.get("page_count"),
        processing_time_ms=result.get("processing_time_ms"),
        error=result.get("error"),
    )


@router.get("/drawing/upload/{upload_id}/pdf")
async def serve_upload_pdf(upload_id: str):
    """Serve the uploaded PDF file for display in Syncfusion viewer."""
    from backend.services.drawing_processor import get_upload_dir
    from fastapi.responses import FileResponse
    upload_dir = get_upload_dir(upload_id)
    pdf_files = list(upload_dir.glob("*.pdf"))
    if not pdf_files:
        raise HTTPException(status_code=404, detail="PDF not found for this upload.")
    return FileResponse(str(pdf_files[0]), media_type="application/pdf")


@router.post("/drawing/export-excel")
async def export_comparison_excel(
    upload_id: str,
    ref_upload_id: Optional[str] = None,
    title: Optional[str] = None,
    project_info: Optional[str] = None,
):
    """Generate a structured Excel comparison report for one or two uploaded drawings.

    If ref_upload_id is provided, produces a 5-sheet comparison workbook
    (Summary / Inconsistent / Review / Could-not-correlate / Consistent).
    Otherwise produces a single-doc extraction workbook.
    """
    from fastapi.responses import StreamingResponse as _StreamingResponse
    from backend.services.excel_report_generator import generate_comparison_excel

    try:
        buf, meta = generate_comparison_excel(upload_id, ref_upload_id, title, project_info)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        logger.error("Excel export failed for upload %s: %s", upload_id, exc)
        raise HTTPException(status_code=500, detail=f"Excel generation failed: {exc}")

    safe_id = upload_id[:8].replace("/", "_")
    filename = f"review_report_{safe_id}.xlsx"
    return _StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition":    f'attachment; filename="{filename}"',
            "Access-Control-Expose-Headers": (
                "X-Comparison-Status, X-Strategy, X-Doc-Type-Main, X-Doc-Type-Ref"
            ),
            "X-Comparison-Status": meta.get("status", "OK"),
            "X-Strategy":          meta.get("strategy", ""),
            "X-Doc-Type-Main":     meta.get("main_type", ""),
            "X-Doc-Type-Ref":      meta.get("ref_type", ""),
        },
    )


@router.post("/drawing/drawing-review-excel")
async def export_drawing_review_excel(
    upload_id: str,
    ref_upload_id: str,
    title: Optional[str] = None,
):
    """Generate a Drawing Review Excel by comparing vision-analysis beam data for two uploads.

    Uses result.json cached beam data — no additional Gemini calls.
    Returns a 5-sheet workbook: Summary / Inconsistent / Review / Verify / Consistent.
    """
    from fastapi.responses import StreamingResponse as _StreamingResponse
    from backend.services.excel_report_generator import generate_drawing_review_excel

    try:
        buf, meta = generate_drawing_review_excel(upload_id, ref_upload_id, title)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        logger.error("Drawing review Excel export failed for %s vs %s: %s", upload_id, ref_upload_id, exc)
        raise HTTPException(status_code=500, detail=f"Excel generation failed: {exc}")

    safe_id = upload_id[:8].replace("/", "_")
    filename = f"drawing_review_{safe_id}.xlsx"
    return _StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Access-Control-Expose-Headers": "X-Comparison-Status, X-Strategy",
            "X-Comparison-Status": meta.get("status", "OK"),
            "X-Strategy": meta.get("strategy", "id_join"),
        },
    )


@router.post("/drawing/drawing-review-excel-from-report")
async def export_drawing_review_excel_from_report(request: Request):
    """Generate a styled Drawing Review Excel from the AI report markdown text.

    Body: { review_text, primary_filename?, ref_filename? }
    Returns a 4-sheet openpyxl workbook: Summary / A. Inconsistent / Consistent / Missing.
    """
    from fastapi.responses import StreamingResponse as _StreamingResponse
    from backend.services.excel_report_generator import generate_drawing_review_excel_from_report

    body = await request.json()
    review_text    = body.get("review_text", "")
    primary_fn     = body.get("primary_filename", "")
    ref_fn         = body.get("ref_filename", "")

    if not review_text:
        raise HTTPException(status_code=400, detail="review_text is required")

    try:
        buf, meta = generate_drawing_review_excel_from_report(review_text, primary_fn, ref_fn)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error("Drawing review Excel (from-report) failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Excel generation failed: {exc}")

    safe_fn = (primary_fn or "drawing_review").replace(" ", "_")[:30]
    filename = f"{safe_fn}.xlsx"
    return _StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Access-Control-Expose-Headers": "X-Total, X-Inconsistent, X-Consistent, X-Missing",
            "X-Total":        str(meta.get("total", 0)),
            "X-Inconsistent": str(meta.get("inconsistent", 0)),
            "X-Consistent":   str(meta.get("consistent", 0)),
            "X-Missing":      str(meta.get("missing", 0)),
        },
    )


@router.post("/drawing/bbs-data")
async def get_bbs_data(upload_id: str):
    """Return Bar Bending Schedule as JSON for in-chat display."""
    from backend.services.drawing_processor import get_upload_dir
    from backend.services.beam_detail_extractor import (
        extract_beam_details, calculate_bbs, bbs_summary,
    )

    upload_dir = get_upload_dir(upload_id)
    img_path = upload_dir / "page_1.png"
    if not img_path.exists():
        raise HTTPException(status_code=404, detail=f"page_1.png not found for upload {upload_id}")

    try:
        beams = extract_beam_details(img_path)
    except Exception as exc:
        logger.error("BBS data extraction failed for upload %s: %s", upload_id, exc)
        raise HTTPException(status_code=500, detail=f"Extraction failed: {exc}")

    if not beams:
        raise HTTPException(status_code=422, detail="No beam details could be extracted from this drawing")

    result = []
    for beam in beams:
        rows    = calculate_bbs(beam)
        summary = bbs_summary(beam, rows)
        result.append({
            "beam_id":    beam.get("beam_id", "Beam"),
            "width_mm":   beam.get("width_mm"),
            "depth_mm":   beam.get("depth_mm"),
            "span_mm":    beam.get("span_mm"),
            "cover_mm":   beam.get("cover_mm"),
            "bbs_rows":   rows,
            "summary":    summary,
        })

    return {"beams": result, "upload_id": upload_id}


@router.post("/drawing/export-bbs-excel")
async def export_bbs_excel(upload_id: str):
    """Generate a Bar Bending Schedule Excel from a beam detail drawing."""
    from fastapi.responses import StreamingResponse as _StreamingResponse
    from backend.services.excel_report_generator import generate_bbs_excel

    try:
        buf = generate_bbs_excel(upload_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        logger.error("BBS Excel export failed for upload %s: %s", upload_id, exc)
        raise HTTPException(status_code=500, detail=f"BBS generation failed: {exc}")

    safe_id = upload_id[:8].replace("/", "_")
    filename = f"bbs_{safe_id}.xlsx"
    return _StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/drawing/upload/{upload_id}/details")
async def get_upload_details(upload_id: str):
    """Return full extraction details for an uploaded drawing.

    Includes text per page, tables, and vision analyses — used by the
    frontend ReviewPipelinePanel to show extraction details on demand.
    """
    from backend.services.drawing_processor import load_processing_result

    result = load_processing_result(upload_id)
    if not result:
        raise HTTPException(status_code=404, detail="Upload not found or still processing.")

    return {
        "upload_id": upload_id,
        "filename": result.get("filename"),
        "file_type": result.get("file_type"),
        "page_count": result.get("page_count"),
        "processing_time_ms": result.get("processing_time_ms"),
        "status": result.get("status"),
        "text_pages": result.get("text_pages", []),
        "tables": result.get("tables", []),
        "vision_analyses": result.get("vision_analyses", []),
    }


# ── Submittal Review Trigger Endpoint ────────────────────────────────────────


@router.post("/submittal-review/trigger", response_model=SubmittalReviewTriggerResponse)
async def trigger_submittal_review(body: SubmittalReviewTriggerRequest, request: Request):
    """Trigger an automatic AI submittal review as a background task.

    Called by the frontend after a submittal is saved with AI review documents.
    Downloads the documents, processes them, runs the submittal_review agent,
    and saves the review to the Zepth database.
    """
    import asyncio

    from backend.services.submittal_review_service import run_submittal_review

    logger.info("[REVIEW-TRIGGER] Received trigger request: submittal_item_id=%d, project_id=%s, user_id=%s, client_id=%s",
                body.submittal_item_id, body.project_id, body.user_id, body.client_id)

    # Check idempotency — don't start another review if one is already running
    review_tasks: dict = getattr(request.app.state, "review_tasks", {})
    task_key = body.submittal_item_id

    if task_key in review_tasks:
        existing_task = review_tasks[task_key]
        if not existing_task.done():
            logger.info(
                "[REVIEW-TRIGGER] Review already running for submittal %d, skipping",
                body.submittal_item_id,
            )
            return SubmittalReviewTriggerResponse(
                submittal_item_id=body.submittal_item_id,
                status="already_running",
                message="A review is already in progress for this submittal.",
            )

    # Spawn the review as a background task
    llm = request.app.state.llm
    qdrant_client = getattr(request.app.state, "qdrant_client", None)
    base_url = request.app.state.base_url

    async def _run_and_cleanup():
        try:
            await run_submittal_review(
                submittal_item_id=body.submittal_item_id,
                project_id=body.project_id,
                token=body.token,
                user_id=body.user_id,
                client_id=body.client_id,
                llm=llm,
                qdrant_client=qdrant_client,
                base_url=base_url,
                selected_rag_agents=body.selected_rag_agents,
                upload_id=body.upload_id,
            )
        finally:
            # Remove from active tasks when done
            review_tasks.pop(task_key, None)

    task = asyncio.create_task(_run_and_cleanup())
    review_tasks[task_key] = task

    logger.info("[REVIEW-TRIGGER] ✓ Background task started for submittal %d (base_url=%s)",
                body.submittal_item_id, base_url)

    return SubmittalReviewTriggerResponse(
        submittal_item_id=body.submittal_item_id,
        status="pending",
        message="AI review has been triggered and is processing in the background.",
    )


# ── RFI Review Trigger Endpoint ──────────────────────────────────────────────


@router.post("/rfi-review/trigger", response_model=RFIReviewTriggerResponse)
async def trigger_rfi_review(body: RFIReviewTriggerRequest, request: Request):
    """Trigger the RFI Pre-Review agent as a background task (v1.3).

    Two callers: the authenticated frontend proxy (manual button, event
    'manual') and the Zepth Core server ping fired when the manager submits the
    RFI into review (event 'review_started', authenticated by X-Internal-Secret).
    """
    import asyncio
    import hmac as _hmac
    from backend.services.rfi_review_service import run_rfi_review

    settings = get_settings()
    logger.info(
        "[RFI-REVIEW-TRIGGER] rfi_id=%s project_id=%s user_id=%s event=%s",
        body.rfi_id, body.project_id, body.user_id, body.event,
    )

    is_server_ping = body.event == "review_started"
    if is_server_ping:
        provided = request.headers.get("X-Internal-Secret", "")
        if not settings.zepth_webhook_secret or not _hmac.compare_digest(
            provided, settings.zepth_webhook_secret
        ):
            raise HTTPException(status_code=401, detail="Invalid or missing X-Internal-Secret")
    elif not body.token:
        raise HTTPException(status_code=401, detail="token is required for user-triggered reviews")

    user_id = body.user_id or settings.ai_service_account_id

    rfi_tasks: dict = getattr(request.app.state, "rfi_review_tasks", None)
    if rfi_tasks is None:
        rfi_tasks = {}
        request.app.state.rfi_review_tasks = rfi_tasks

    task_key = f"{body.project_id}:{body.rfi_id}"
    existing = rfi_tasks.get(task_key)
    if existing and not existing.done():
        return RFIReviewTriggerResponse(
            rfi_id=body.rfi_id,
            status="already_running",
            message="An RFI review is already in progress.",
        )

    # Double-fire protection for server pings: both review-start entry points in
    # Core fire this event, so skip when a completed review already exists.
    if is_server_ping:
        try:
            from backend.rfi_review import api_helpers as _rfi_tools

            _auth = UserTokenAuth(
                token=body.token, user_id=user_id,
                base_url=settings.zepth_base_url, client_id=body.client_id,
                subdomain=settings.zepth_subdomain,
            )
            existing_review = await asyncio.to_thread(
                _rfi_tools.get_ai_review, rfi_id=body.rfi_id, auth=_auth
            )
            if isinstance(existing_review, dict) and (
                existing_review.get("ai_review_status") == "completed"
                or existing_review.get("ai_review_text")
            ):
                logger.info("[RFI-REVIEW-TRIGGER] skipping — completed review already exists")
                return RFIReviewTriggerResponse(
                    rfi_id=body.rfi_id,
                    status="skipped_existing",
                    message="A completed AI review already exists for this RFI.",
                )
        except Exception as e:
            logger.warning("[RFI-REVIEW-TRIGGER] existing-review check failed (continuing): %s", e)

    async def _run_and_cleanup():
        try:
            await run_rfi_review(
                rfi_id=body.rfi_id,
                project_id=body.project_id,
                user_id=user_id,
                token=body.token,
                client_id=body.client_id,
                selected_rag_agents=body.selected_rag_agents,
                trigger_form_fields={
                    "rfi_type": body.rfi_type,
                    "floors_selected": body.floors_selected,
                    "discipline": body.discipline,
                    "spec_section": body.spec_section,
                    "drawing_refs": body.drawing_refs,
                    "ai_ref_doc_ids": body.ai_ref_doc_ids,
                },
            )
        except Exception as e:
            logger.exception("[RFI-REVIEW-TRIGGER] run_rfi_review failed: %s", e)
        finally:
            rfi_tasks.pop(task_key, None)

    task = asyncio.create_task(_run_and_cleanup())
    rfi_tasks[task_key] = task

    return RFIReviewTriggerResponse(
        rfi_id=body.rfi_id,
        status="pending",
        message="RFI pre-review has been triggered.",
    )


# ── RFI Memory (Tool 2 — closed-RFI corpus) ──────────────────────────────────
from backend.api.models import (  # noqa: E402
    RfiMemoryIngestRequest,
    RfiMemorySearchRequest,
    RfiMemoryDeleteRequest,
)


def _require_internal_secret(request: Request) -> None:
    import hmac as _hmac

    settings = get_settings()
    provided = request.headers.get("X-Internal-Secret", "")
    if not settings.zepth_webhook_secret or not _hmac.compare_digest(
        provided, settings.zepth_webhook_secret
    ):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Internal-Secret")


@router.post("/rfi-memory/ingest")
async def rfi_memory_ingest(body: RfiMemoryIngestRequest, request: Request):
    """Ingest one closed RFI (question + signed answer). Idempotent upsert.

    Fired by Zepth Core on close/redistribute, and by the backfill script.
    Never blocks closing — Core calls this fire-and-forget.
    """
    import asyncio

    from backend.rfi_memory import store as rfi_memory_store

    _require_internal_secret(request)
    ok = await asyncio.to_thread(
        rfi_memory_store.ingest_closed_rfi,
        project_id=body.project_id,
        rfi_id=body.rfi_id,
        rfi_number=body.rfi_number,
        title=body.title,
        question=body.question,
        official_response=body.official_response,
        rfi_type=body.rfi_type,
        discipline=body.discipline,
        closed_at=body.closed_at,
        commercial_override=body.commercial_override,
    )
    return {"status": "success" if ok else "skipped", "rfi_id": body.rfi_id}


@router.post("/rfi-memory/search")
async def rfi_memory_search(body: RfiMemorySearchRequest, request: Request):
    """Search the closed-RFI memory within one project (used by Gatekeeper checks)."""
    import asyncio

    from backend.rfi_memory import store as rfi_memory_store

    _require_internal_secret(request)
    results = await asyncio.to_thread(
        rfi_memory_store.search_closed_rfis,
        project_id=body.project_id,
        query_text=body.query,
        limit=body.limit,
    )
    return {"status": "success", "results": results}


@router.post("/rfi-manager/event")
async def rfi_manager_event(body: dict, request: Request):
    """Tool 5 event spine — a signal, not an action. Zepth Core pings here on
    every RFI transition; the per-RFI manager recomputes idempotently."""
    import asyncio

    from backend.rfi_manager.service import handle_event

    _require_internal_secret(request)
    event = str(body.get("event") or "")
    rfi_id = str(body.get("rfi_id") or "")
    if not event or not rfi_id:
        raise HTTPException(status_code=400, detail="event and rfi_id are required")
    asyncio.create_task(handle_event(event, rfi_id, int(body.get("project_id") or 0)))
    return {"status": "accepted", "event": event, "rfi_id": rfi_id}


@router.post("/rfi-draft/variants")
async def rfi_draft_variants(body: dict, request: Request):
    """Tool 1 — three styled rewrites of the Drafter's suggestion, on demand.

    Synchronous (one fast LLM call, no pipeline re-run): the caller gets the
    variants back directly; they are also persisted into
    review_meta.suggested_alternatives."""
    from backend.rfi_review.variants import generate_variants

    if not str(body.get("token") or ""):
        _require_internal_secret(request)
    rfi_id = str(body.get("rfi_id") or "")
    if not rfi_id:
        raise HTTPException(status_code=400, detail="rfi_id is required")
    return await generate_variants(rfi_id, int(body.get("project_id") or 0),
                                   guidance=str(body.get("guidance") or ""),
                                   user_id=int(body.get("user_id") or 0))


@router.post("/rfi-assembler/compose")
async def rfi_assembler_compose(body: dict, request: Request):
    """Tool 6 — compose the consolidated proposed response.

    Two callers: the review.completed server signal (internal secret) and the
    manager's on-demand "Compose proposed response" button (authenticated via
    the Express proxy, which forwards the user token in the body)."""
    import asyncio

    from backend.rfi_assembler.service import compose

    if not str(body.get("token") or ""):
        _require_internal_secret(request)
    rfi_id = str(body.get("rfi_id") or "")
    if not rfi_id:
        raise HTTPException(status_code=400, detail="rfi_id is required")
    asyncio.create_task(compose(rfi_id, int(body.get("project_id") or 0), trigger="manual",
                                variation=bool(body.get("variation")),
                                guidance=str(body.get("guidance") or "")))
    return {"status": "accepted", "rfi_id": rfi_id}


@router.post("/rfi-memory/delete")
async def rfi_memory_delete(body: RfiMemoryDeleteRequest, request: Request):
    """Remove one RFI from the memory (reversibility — behaviour follows)."""
    import asyncio

    from backend.rfi_memory import store as rfi_memory_store

    _require_internal_secret(request)
    ok = await asyncio.to_thread(
        rfi_memory_store.delete_closed_rfi,
        project_id=body.project_id,
        rfi_id=body.rfi_id,
    )
    return {"status": "success" if ok else "not_found", "rfi_id": body.rfi_id}


# ── Gemini Vision Annotation Endpoints ───────────────────────────────────────


@router.post("/submittal-review/gemini-trigger", response_model=GeminiAnnotationTriggerResponse)
async def trigger_gemini_annotation(body: GeminiAnnotationTriggerRequest, request: Request):
    """Run Gemini Vision on a submittal PDF and store structured annotations as JSON.

    Fire-and-forget: returns immediately with status="pending".
    Poll GET /submittal-review/annotations/{id} to check when annotations are ready.
    """
    import asyncio as _asyncio

    from backend.services.gemini_annotation_store import save_annotations
    from backend.services.gemini_vision_analyzer import analyze_submittal_with_gemini

    settings = get_settings()
    base_url = request.app.state.base_url
    cdn_url = settings.zepth_cdn_url

    # Idempotency — skip if analysis is already running for this submittal
    if not hasattr(request.app.state, "gemini_tasks"):
        request.app.state.gemini_tasks = {}
    gemini_tasks: dict = request.app.state.gemini_tasks

    existing = gemini_tasks.get(body.submittal_item_id)
    if existing and not existing.done():
        logger.info("[GEMINI-TRIGGER] Already running for submittal %d", body.submittal_item_id)
        return GeminiAnnotationTriggerResponse(
            submittal_item_id=body.submittal_item_id,
            status="already_running",
            message="Gemini Vision analysis is already in progress for this submittal.",
        )

    async def _run():
        try:
            logger.info("[GEMINI-TRIGGER] Starting analysis for submittal %d", body.submittal_item_id)
            annotations = await analyze_submittal_with_gemini(
                body.submittal_item_id,
                body.token,
                body.user_id,
                base_url,
                cdn_url,
                body.project_id,
            )
            save_annotations(body.submittal_item_id, annotations)
            logger.info("[GEMINI-TRIGGER] ✓ Completed for submittal %d — %d annotations saved",
                        body.submittal_item_id, len(annotations))
        except Exception as e:
            logger.error("[GEMINI-TRIGGER] ✗ Failed for submittal %d: %s",
                         body.submittal_item_id, e)
        finally:
            gemini_tasks.pop(body.submittal_item_id, None)

    task = _asyncio.create_task(_run())
    gemini_tasks[body.submittal_item_id] = task

    logger.info("[GEMINI-TRIGGER] Background task started for submittal %d", body.submittal_item_id)
    return GeminiAnnotationTriggerResponse(
        submittal_item_id=body.submittal_item_id,
        status="pending",
        message="Gemini Vision analysis started. Poll /annotations/{id} to check when ready.",
    )


@router.get("/submittal-review/annotations/{submittal_item_id}")
async def get_gemini_annotations(submittal_item_id: int, request: Request):
    """Return saved Gemini Vision annotations for a submittal.

    Returns {"status": "not_found", "annotations": []} when no analysis has run yet.
    Returns {"status": "completed", "annotations": [...]} when done.
    Returns {"status": "processing"} when analysis is still running.
    """
    from backend.services.gemini_annotation_store import load_annotations

    # Check if analysis is still in progress
    gemini_tasks: dict = getattr(request.app.state, "gemini_tasks", {})
    if submittal_item_id in gemini_tasks:
        task = gemini_tasks[submittal_item_id]
        if not task.done():
            return {
                "submittal_item_id": submittal_item_id,
                "status": "processing",
                "annotations": [],
                "total": 0,
            }

    data = load_annotations(submittal_item_id)
    if data is None:
        return {
            "submittal_item_id": submittal_item_id,
            "status": "not_found",
            "annotations": [],
            "total": 0,
        }
    return data


@router.post("/submittal-review/annotation-status")
async def update_annotation_status(body: UpdateAnnotationStatusRequest):
    """Update the accept/reject/pending status of a single annotation."""
    from backend.services.gemini_annotation_store import update_one_status

    if body.status not in ("accepted", "rejected", "pending"):
        raise HTTPException(status_code=400, detail=f"Invalid status: {body.status!r}")

    ok = update_one_status(body.submittal_item_id, body.annotation_id, body.status)
    if not ok:
        raise HTTPException(
            status_code=404,
            detail=f"No annotations found for submittal {body.submittal_item_id}.",
        )
    return {"success": True}


@router.post("/submittal-review/annotation-status-bulk")
async def update_annotation_status_bulk(body: BulkAnnotationStatusRequest):
    """Update the accept/reject/pending status for ALL annotations of a submittal."""
    from backend.services.gemini_annotation_store import update_all_status

    if body.status not in ("accepted", "rejected", "pending"):
        raise HTTPException(status_code=400, detail=f"Invalid status: {body.status!r}")

    ok = update_all_status(body.submittal_item_id, body.status)
    if not ok:
        raise HTTPException(
            status_code=404,
            detail=f"No annotations found for submittal {body.submittal_item_id}.",
        )
    return {"success": True}


@router.post("/submittal-review/annotate-upload", response_model=AnnotateUploadResponse)
async def annotate_upload(body: AnnotateUploadRequest):
    """Annotate an already-uploaded PDF using a natural language prompt.

    Workflow:
      1. Frontend uploads PDF via POST /api/drawing/upload → gets upload_id
      2. User types a prompt ("annotate the parking area only")
      3. Frontend calls this endpoint with upload_id + user_prompt
      4. Gemini Vision analyzes the PDF focused on the prompt
      5. Annotations are saved and a viewer_url is returned
      6. Frontend renders the "View Annotated Drawing" button using viewer_url
    """
    from backend.services.gemini_annotation_store import save_annotations
    from backend.services.gemini_vision_analyzer import analyze_upload_with_prompt
    from backend.services.drawing_processor import get_upload_dir

    annotation_id = body.annotation_id.strip() or body.upload_id

    # Validate upload exists
    upload_dir = get_upload_dir(body.upload_id)
    if not upload_dir.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Upload not found: {body.upload_id}. Upload the PDF first via POST /api/drawing/upload.",
        )

    try:
        annotations = await analyze_upload_with_prompt(
            upload_id=body.upload_id,
            user_prompt=body.user_prompt,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("[ANNOTATE-UPLOAD] Failed for upload_id=%s: %s", body.upload_id, e)
        return AnnotateUploadResponse(
            annotation_id=annotation_id,
            status="failed",
            annotation_count=0,
            message=str(e),
        )

    save_annotations(annotation_id, annotations)
    viewer_url = f"/api/submittal-review/gemini-annotations/{annotation_id}"
    document_url = f"/api/drawing/upload/{body.upload_id}/pdf"
    logger.info("[ANNOTATE-UPLOAD] upload=%s → %d annotations saved as %s",
                body.upload_id, len(annotations), annotation_id)

    return AnnotateUploadResponse(
        annotation_id=annotation_id,
        status="completed",
        annotation_count=len(annotations),
        message=f"Annotation complete. {len(annotations)} annotation(s) generated.",
        viewer_url=viewer_url,
        annotations=annotations,
        document_url=document_url,
    )

# ── Drawing Review Endpoints ──────────────────────────────────────────────────


@router.post("/drawing-review/trigger", response_model=DrawingReviewTriggerResponse)
async def trigger_drawing_review(body: DrawingReviewTriggerRequest, request: Request):
    """Trigger an AI drawing-vs-drawing review as a background task.

    Both primary and reference PDFs must already be uploaded via
    POST /api/drawing/upload so their upload_ids exist in the drawing cache.
    Results are stored in app.state.drawing_review_jobs[job_id] — no DB needed.
    """
    import asyncio
    import uuid

    from backend.services.drawing_processor import load_processing_result
    from backend.services.drawing_review_service import run_drawing_review

    job_id = str(uuid.uuid4())

    llm = request.app.state.llm
    qdrant_client = getattr(request.app.state, "qdrant_client", None)
    base_url = request.app.state.base_url

    # Initialize job store if not present
    if not hasattr(request.app.state, "drawing_review_jobs"):
        request.app.state.drawing_review_jobs = {}

    request.app.state.drawing_review_jobs[job_id] = {
        "job_id": job_id,
        "status": "pending",
        "review_text": None,
        "review_meta": None,
        "error": None,
    }

    async def _run_and_store():
        try:
            # Wait for all uploads to finish processing (poll every 5s, max 30 min)
            # Large A0/A1 drawings: ~5-6 min/page (60s table timeout + 12 tiles × 25s Gemini each)
            all_ids = [body.primary_upload_id] + (body.reference_upload_ids or [])
            max_wait = 1800  # 30 minutes
            poll_interval = 5
            elapsed = 0
            while elapsed < max_wait:
                all_ready = True
                for uid in all_ids:
                    r = await asyncio.get_event_loop().run_in_executor(
                        None, load_processing_result, uid
                    )
                    if not r:
                        all_ready = False
                        break
                    if r.get("status") == "failed":
                        raise ValueError(
                            f"Drawing upload '{uid}' failed during processing: {r.get('error', 'unknown')}"
                        )
                if all_ready:
                    break
                logger.info("[DRAWING-REVIEW] job %s waiting for uploads to finish processing (%ds)…", job_id, elapsed)
                await asyncio.sleep(poll_interval)
                elapsed += poll_interval
            else:
                raise TimeoutError(
                    f"Uploads did not finish processing within {max_wait}s. IDs: {all_ids}"
                )

            result = await run_drawing_review(
                job_id=job_id,
                primary_upload_id=body.primary_upload_id,
                reference_upload_ids=body.reference_upload_ids,
                project_id=body.project_id,
                token=body.token,
                user_id=body.user_id,
                client_id=body.client_id,
                llm=llm,
                qdrant_client=qdrant_client,
                base_url=base_url,
                selected_rag_agents=body.selected_rag_agents,
                user_message=body.user_message,
            )
            request.app.state.drawing_review_jobs[job_id].update(result)
        except Exception as exc:
            logger.error("[DRAWING-REVIEW-TRIGGER] job %s failed: %s", job_id, exc)
            request.app.state.drawing_review_jobs[job_id].update({
                "status": "failed",
                "error": str(exc),
            })

    asyncio.create_task(_run_and_store())

    logger.info("[DRAWING-REVIEW-TRIGGER] job %s started (primary=%s, refs=%s)",
                job_id, body.primary_upload_id, body.reference_upload_ids)

    return DrawingReviewTriggerResponse(job_id=job_id, status="pending", message="Drawing review started.")


@router.get("/drawing-review/{job_id}", response_model=DrawingReviewJobResponse)
async def get_drawing_review(job_id: str, request: Request):
    """Poll drawing review job status and result."""
    jobs = getattr(request.app.state, "drawing_review_jobs", {})
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found.")
    return DrawingReviewJobResponse(**job)
