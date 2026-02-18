"""Daily report service: KPI computation + LLM insight generation + in-memory cache."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

import httpx

from backend.auth.manager import AuthManager
from backend.services.kpi import compute_dashboard_kpis
from backend.services.submittal_kpi import compute_submittal_kpis
from backend.services.authority_approval_kpi import compute_authority_approval_kpis
from backend.services.rfi_kpi import compute_rfi_kpis
from backend.services.risk_module_kpi import compute_risk_module_kpis

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# In-memory cache  {project_id: report_dict}
# ---------------------------------------------------------------------------
_report_cache: dict[int, dict[str, Any]] = {}

_TIMEOUT = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0)

# Status IDs for "Pending Review" group (same as kpi.py)
_PENDING_REVIEW_IDS = [225, 226]


def get_cached_report(project_id: int) -> dict[str, Any] | None:
    """Return the cached report for *project_id*, or ``None``."""
    return _report_cache.get(project_id)


def _fetch_pending_discipline_breakdown(
    auth_manager: AuthManager,
    base_url: str,
    project_id: int,
) -> dict[str, int]:
    """Fetch pending-review docs and group counts by discipline."""
    headers = auth_manager.get_auth_headers()
    body = {
        "project_id": project_id,
        "user_id": str(auth_manager.user_id),
        "page": 1,
        "length": 200,
        "sort_column_idx": None,
        "sort_by": "desc",
        "filter_type": "",
        "advanced_search_text": "",
        "document_no": "",
        "name": "",
        "revision": "",
        "type": [],
        "discipline": [],
        "status": _PENDING_REVIEW_IDS,
        "stage": [],
        "get_previous_check": 0,
        "token": auth_manager.get_valid_token(),
    }

    resp = httpx.post(
        f"{base_url}/document-register/filterDocs",
        headers=headers,
        json=body,
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()

    breakdown: dict[str, int] = {}
    for doc in data.get("data", []):
        disc = doc.get("discipline_name") or doc.get("discipline") or "Unknown"
        breakdown[disc] = breakdown.get(disc, 0) + 1

    return breakdown


def _generate_insights_via_llm(
    llm,
    kpi_data: dict[str, Any],
    discipline_breakdown: dict[str, int],
    submittal_kpi_data: dict[str, Any] | None = None,
    authority_kpi_data: dict[str, Any] | None = None,
    rfi_kpi_data: dict[str, Any] | None = None,
    risk_kpi_data: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Call the LLM directly (not agent graph) for fast insight generation.

    Returns a dict with insight keys for each KPI across all agents.
    """
    kpis = kpi_data["kpis"]

    prompt_lines = [
        "You are an AI construction project analyst. Given the following KPIs and "
        "discipline breakdown for pending documents, provide a 1-2 sentence insight "
        "for each KPI. Be specific and actionable.",
        "",
        f"KPI 1 - Documents Pending Review: {kpis['documents_pending_review']['value']}",
        f"KPI 2 - Overdue Document Reviews (>7 days): {kpis['overdue_document_reviews']['value']}",
        f"KPI 3 - Documents Uploaded in Last 24h: {kpis['documents_uploaded_24h']['value']}",
        "",
        f"Discipline breakdown of pending docs: {json.dumps(discipline_breakdown)}",
    ]

    response_keys = '{"pending_insight": "...", "overdue_insight": "...", "uploaded_insight": "..."'

    if submittal_kpi_data:
        s_kpis = submittal_kpi_data["kpis"]
        prompt_lines += [
            "",
            f"KPI 4 - Open Submittals: {s_kpis['open_submittals']['value']}",
            f"KPI 5 - Overdue Submittals (past required date): {s_kpis['overdue_submittals']['value']}",
            f"KPI 6 - Ball-in-Court Items (awaiting action): {s_kpis['ball_in_court_items']['value']}",
        ]
        response_keys += ', "open_submittals_insight": "...", "overdue_submittals_insight": "...", "ball_in_court_insight": "..."'

    if authority_kpi_data:
        a_kpis = authority_kpi_data["kpis"]
        prompt_lines += [
            "",
            f"KPI 7 - Draft Approval Trackers: {a_kpis['draft_trackers']['value']}",
            f"KPI 8 - Stale Approval Trackers (>90 days): {a_kpis['stale_trackers']['value']}",
            f"KPI 9 - Avg Publish Version: {a_kpis['avg_publish_version']['value']}",
        ]
        response_keys += ', "draft_trackers_insight": "...", "stale_trackers_insight": "...", "avg_publish_version_insight": "..."'

    if rfi_kpi_data:
        r_kpis = rfi_kpi_data["kpis"]
        prompt_lines += [
            "",
            f"KPI 10 - Open RFIs: {r_kpis['open_rfis']['value']}",
            f"KPI 11 - Overdue RFIs: {r_kpis['overdue_rfis']['value']}",
            f"KPI 12 - Avg Response Time (days): {r_kpis['avg_response_time_days']['value']}",
        ]
        response_keys += ', "open_rfis_insight": "...", "overdue_rfis_insight": "...", "avg_response_time_insight": "..."'

    if risk_kpi_data:
        rk_kpis = risk_kpi_data["kpis"]
        prompt_lines += [
            "",
            f"KPI 13 - Total Risks: {rk_kpis['total_risks']['value']}",
            f"KPI 14 - Overdue Risks: {rk_kpis['overdue_risks']['value']}",
            f"KPI 15 - Unassessed Risks: {rk_kpis['unassessed_risks']['value']}",
        ]
        response_keys += ', "total_risks_insight": "...", "overdue_risks_insight": "...", "unassessed_risks_insight": "..."'

    response_keys += "}"

    prompt_lines += [
        "",
        "Respond ONLY with valid JSON (no markdown, no code fences) in this exact format:",
        response_keys,
    ]

    prompt = "\n".join(prompt_lines)

    try:
        response = llm.invoke(prompt)
        content = response.content.strip()
        # Strip markdown code fences if present
        if content.startswith("```"):
            content = content.split("\n", 1)[1] if "\n" in content else content[3:]
            if content.endswith("```"):
                content = content[:-3].strip()
        insights = json.loads(content)
        result = {
            "pending_insight": insights.get("pending_insight", ""),
            "overdue_insight": insights.get("overdue_insight", ""),
            "uploaded_insight": insights.get("uploaded_insight", ""),
        }
        if submittal_kpi_data:
            result["open_submittals_insight"] = insights.get("open_submittals_insight", "")
            result["overdue_submittals_insight"] = insights.get("overdue_submittals_insight", "")
            result["ball_in_court_insight"] = insights.get("ball_in_court_insight", "")
        if authority_kpi_data:
            result["draft_trackers_insight"] = insights.get("draft_trackers_insight", "")
            result["stale_trackers_insight"] = insights.get("stale_trackers_insight", "")
            result["avg_publish_version_insight"] = insights.get("avg_publish_version_insight", "")
        if rfi_kpi_data:
            result["open_rfis_insight"] = insights.get("open_rfis_insight", "")
            result["overdue_rfis_insight"] = insights.get("overdue_rfis_insight", "")
            result["avg_response_time_insight"] = insights.get("avg_response_time_insight", "")
        if risk_kpi_data:
            result["total_risks_insight"] = insights.get("total_risks_insight", "")
            result["overdue_risks_insight"] = insights.get("overdue_risks_insight", "")
            result["unassessed_risks_insight"] = insights.get("unassessed_risks_insight", "")
        return result
    except Exception:
        logger.exception("LLM insight generation failed, using fallback insights")
        result = {
            "pending_insight": f"{kpis['documents_pending_review']['value']} documents are awaiting review.",
            "overdue_insight": f"{kpis['overdue_document_reviews']['value']} reviews are overdue by more than 7 days.",
            "uploaded_insight": f"{kpis['documents_uploaded_24h']['value']} documents were uploaded in the last 24 hours.",
        }
        if submittal_kpi_data:
            s_kpis = submittal_kpi_data["kpis"]
            result["open_submittals_insight"] = f"{s_kpis['open_submittals']['value']} submittals are currently open."
            result["overdue_submittals_insight"] = f"{s_kpis['overdue_submittals']['value']} submittals are past their required date."
            result["ball_in_court_insight"] = f"{s_kpis['ball_in_court_items']['value']} submittals are awaiting action."
        if authority_kpi_data:
            a_kpis = authority_kpi_data["kpis"]
            result["draft_trackers_insight"] = f"{a_kpis['draft_trackers']['value']} approval trackers are still in draft."
            result["stale_trackers_insight"] = f"{a_kpis['stale_trackers']['value']} trackers have not been updated in over 90 days."
            result["avg_publish_version_insight"] = f"Average publish version across trackers is {a_kpis['avg_publish_version']['value']}."
        if rfi_kpi_data:
            r_kpis = rfi_kpi_data["kpis"]
            result["open_rfis_insight"] = f"{r_kpis['open_rfis']['value']} RFIs are currently open."
            result["overdue_rfis_insight"] = f"{r_kpis['overdue_rfis']['value']} RFIs are past their due date."
            result["avg_response_time_insight"] = f"Average RFI response time is {r_kpis['avg_response_time_days']['value']} days."
        if risk_kpi_data:
            rk_kpis = risk_kpi_data["kpis"]
            result["total_risks_insight"] = f"{rk_kpis['total_risks']['value']} risks are registered on the project."
            result["overdue_risks_insight"] = f"{rk_kpis['overdue_risks']['value']} risks are overdue for reassessment."
            result["unassessed_risks_insight"] = f"{rk_kpis['unassessed_risks']['value']} risks have not been assessed yet."
        return result


def generate_daily_report(
    auth_manager: AuthManager,
    base_url: str,
    project_id: int,
    llm,
) -> dict[str, Any]:
    """Compute KPIs, generate LLM insights, cache and return the report."""

    # 1. Compute document register KPIs (reuse existing kpi.py)
    kpi_data = compute_dashboard_kpis(auth_manager, base_url, project_id)

    # 2. Compute submittal KPIs (graceful — doc KPIs still work if this fails)
    submittal_kpi_data = None
    try:
        submittal_kpi_data = compute_submittal_kpis(auth_manager, base_url, project_id)
    except Exception:
        logger.exception("Submittal KPI computation failed, continuing with doc KPIs only")

    # 3. Compute authority approval KPIs (graceful)
    authority_kpi_data = None
    try:
        authority_kpi_data = compute_authority_approval_kpis(auth_manager, base_url, project_id)
    except Exception:
        logger.exception("Authority approval KPI computation failed, continuing without it")

    # 4. Compute RFI KPIs (graceful)
    rfi_kpi_data = None
    try:
        rfi_kpi_data = compute_rfi_kpis(auth_manager, base_url, project_id)
    except Exception:
        logger.exception("RFI KPI computation failed, continuing without it")

    # 5. Compute risk module KPIs (graceful)
    risk_kpi_data = None
    try:
        risk_kpi_data = compute_risk_module_kpis(auth_manager, base_url, project_id)
    except Exception:
        logger.exception("Risk module KPI computation failed, continuing without it")

    # 6. Fetch discipline breakdown for extra LLM context
    try:
        discipline_breakdown = _fetch_pending_discipline_breakdown(
            auth_manager, base_url, project_id
        )
    except Exception:
        logger.exception("Discipline breakdown fetch failed, continuing without it")
        discipline_breakdown = {}

    # 7. Generate insights via LLM (includes all agent insights when available)
    insights = _generate_insights_via_llm(
        llm, kpi_data, discipline_breakdown,
        submittal_kpi_data, authority_kpi_data, rfi_kpi_data, risk_kpi_data,
    )

    # 8. Attach insights to document KPIs
    kpis = kpi_data["kpis"]
    kpis["documents_pending_review"]["insight"] = insights["pending_insight"]
    kpis["overdue_document_reviews"]["insight"] = insights["overdue_insight"]
    kpis["documents_uploaded_24h"]["insight"] = insights["uploaded_insight"]

    # 9. Merge submittal KPIs + insights
    if submittal_kpi_data:
        s_kpis = submittal_kpi_data["kpis"]
        s_kpis["open_submittals"]["insight"] = insights.get("open_submittals_insight", "")
        s_kpis["overdue_submittals"]["insight"] = insights.get("overdue_submittals_insight", "")
        s_kpis["ball_in_court_items"]["insight"] = insights.get("ball_in_court_insight", "")
        kpis.update(s_kpis)

    # 10. Merge authority approval KPIs + insights
    if authority_kpi_data:
        a_kpis = authority_kpi_data["kpis"]
        a_kpis["draft_trackers"]["insight"] = insights.get("draft_trackers_insight", "")
        a_kpis["stale_trackers"]["insight"] = insights.get("stale_trackers_insight", "")
        a_kpis["avg_publish_version"]["insight"] = insights.get("avg_publish_version_insight", "")
        kpis.update(a_kpis)

    # 11. Merge RFI KPIs + insights
    if rfi_kpi_data:
        r_kpis = rfi_kpi_data["kpis"]
        r_kpis["open_rfis"]["insight"] = insights.get("open_rfis_insight", "")
        r_kpis["overdue_rfis"]["insight"] = insights.get("overdue_rfis_insight", "")
        r_kpis["avg_response_time_days"]["insight"] = insights.get("avg_response_time_insight", "")
        kpis.update(r_kpis)

    # 12. Merge risk module KPIs + insights
    if risk_kpi_data:
        rk_kpis = risk_kpi_data["kpis"]
        rk_kpis["total_risks"]["insight"] = insights.get("total_risks_insight", "")
        rk_kpis["overdue_risks"]["insight"] = insights.get("overdue_risks_insight", "")
        rk_kpis["unassessed_risks"]["insight"] = insights.get("unassessed_risks_insight", "")
        kpis.update(rk_kpis)

    report = {
        "project_id": project_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "kpis": kpis,
    }

    # 13. Cache
    _report_cache[project_id] = report
    logger.info("Daily report generated and cached for project %s", project_id)

    return report
