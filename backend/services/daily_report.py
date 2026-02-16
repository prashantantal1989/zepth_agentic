"""Daily report service: KPI computation + LLM insight generation + in-memory cache."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

import httpx

from backend.auth.manager import AuthManager
from backend.services.kpi import compute_dashboard_kpis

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
) -> dict[str, str]:
    """Call the LLM directly (not agent graph) for fast insight generation.

    Returns a dict with keys: pending_insight, overdue_insight, uploaded_insight.
    """
    kpis = kpi_data["kpis"]
    prompt = (
        "You are an AI construction project analyst. Given the following KPIs and "
        "discipline breakdown for pending documents, provide a 1-2 sentence insight "
        "for each KPI. Be specific and actionable.\n\n"
        f"KPI 1 - Documents Pending Review: {kpis['documents_pending_review']['value']}\n"
        f"KPI 2 - Overdue Document Reviews (>7 days): {kpis['overdue_document_reviews']['value']}\n"
        f"KPI 3 - Documents Uploaded in Last 24h: {kpis['documents_uploaded_24h']['value']}\n\n"
        f"Discipline breakdown of pending docs: {json.dumps(discipline_breakdown)}\n\n"
        "Respond ONLY with valid JSON (no markdown, no code fences) in this exact format:\n"
        '{"pending_insight": "...", "overdue_insight": "...", "uploaded_insight": "..."}'
    )

    try:
        response = llm.invoke(prompt)
        content = response.content.strip()
        # Strip markdown code fences if present
        if content.startswith("```"):
            content = content.split("\n", 1)[1] if "\n" in content else content[3:]
            if content.endswith("```"):
                content = content[:-3].strip()
        insights = json.loads(content)
        return {
            "pending_insight": insights.get("pending_insight", ""),
            "overdue_insight": insights.get("overdue_insight", ""),
            "uploaded_insight": insights.get("uploaded_insight", ""),
        }
    except Exception:
        logger.exception("LLM insight generation failed, using fallback insights")
        return {
            "pending_insight": f"{kpis['documents_pending_review']['value']} documents are awaiting review.",
            "overdue_insight": f"{kpis['overdue_document_reviews']['value']} reviews are overdue by more than 7 days.",
            "uploaded_insight": f"{kpis['documents_uploaded_24h']['value']} documents were uploaded in the last 24 hours.",
        }


def generate_daily_report(
    auth_manager: AuthManager,
    base_url: str,
    project_id: int,
    llm,
) -> dict[str, Any]:
    """Compute KPIs, generate LLM insights, cache and return the report."""

    # 1. Compute KPIs (reuse existing kpi.py)
    kpi_data = compute_dashboard_kpis(auth_manager, base_url, project_id)

    # 2. Fetch discipline breakdown for extra LLM context
    try:
        discipline_breakdown = _fetch_pending_discipline_breakdown(
            auth_manager, base_url, project_id
        )
    except Exception:
        logger.exception("Discipline breakdown fetch failed, continuing without it")
        discipline_breakdown = {}

    # 3. Generate insights via LLM
    insights = _generate_insights_via_llm(llm, kpi_data, discipline_breakdown)

    # 4. Attach insights to each KPI
    kpis = kpi_data["kpis"]
    kpis["documents_pending_review"]["insight"] = insights["pending_insight"]
    kpis["overdue_document_reviews"]["insight"] = insights["overdue_insight"]
    kpis["documents_uploaded_24h"]["insight"] = insights["uploaded_insight"]

    report = {
        "project_id": project_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "kpis": kpis,
    }

    # 5. Cache
    _report_cache[project_id] = report
    logger.info("Daily report generated and cached for project %s", project_id)

    return report
