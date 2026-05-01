"""Zepth Core Safety Violations tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_safety_violations_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_safety_violations agent."""

    _base = base_url.rstrip("/")

    def _auth_body() -> dict:
        return {"token": auth.get_valid_token(), "user_id": str(auth.user_id)}

    def _is_error(raw) -> bool:
        if not isinstance(raw, dict):
            return False
        return "error" in raw or raw.get("status") == "error" or raw.get("status") is False

    def _data(raw, default):
        if isinstance(raw, dict) and "data" in raw:
            return raw["data"]
        return default

    @tool
    def get_core_safety_violations_list(
        project_id: str,
        status: Optional[str] = None,
        violation_type_id: Optional[int] = None,
        reported_by: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 0,
        page_size: int = 20,
    ) -> dict:
        """List safety violations for a project with optional filters.

        Args:
            project_id: The project ID
            status: Filter by status — 'open' / 'resolved'
            violation_type_id: Filter by violation type ID
            reported_by: Filter by reporter user ID
            date_from: Start date YYYY-MM-DD
            date_to: End date YYYY-MM-DD
            page: Page number (1-based). Default: 1
            page_size: Items per page. Default: 20.
        """
        pid = int(project_id)
        body: dict = {**_auth_body(), "project_id": pid, "page": page, "page_size": page_size}
        if status:
            body["status"] = status
        if violation_type_id is not None:
            body["violation_type_id"] = violation_type_id
        if reported_by is not None:
            body["reported_by"] = reported_by
        if date_from:
            body["date_from"] = date_from
        if date_to:
            body["date_to"] = date_to

        raw = safe_request(
            "POST", f"{_base}/safety-violations/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core safety violations",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list safety violations"}

        # API returns: { "data": [...], "total": N }
        items = raw.get("data", []) if isinstance(raw, dict) else []
        total = raw.get("total", len(items) if isinstance(items, list) else 0)

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "reference_number": r.get("reference_number", ""),
                "subject": r.get("subject", ""),
                "severity": r.get("severity", ""),
                "status": r.get("status", ""),
                "discrepancy_categories": r.get("discrepancy_categories", []),
                "report_date": r.get("report_date", ""),
                "priority": r.get("priority", ""),
                "work_stopped": r.get("work_stopped", False),
                "created_at": r.get("created_at", ""),
            })

        return {"total": total, "page": page, "page_size": page_size, "safety_violations": records}

    @tool
    def get_core_safety_violation_detail(violation_id: str) -> dict:
        """Get full details for a single safety violation including actions taken.

        Args:
            violation_id: Numeric violation ID
        """
        rid = int(violation_id)
        raw = safe_request(
            "POST", f"{_base}/safety-violations/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core safety violation details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch safety violation"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        return {
            "id": r.get("id"),
            "reference_number": r.get("reference_number", ""),
            "subject": r.get("subject", ""),
            "description": r.get("description", ""),
            "severity": r.get("severity", ""),
            "status": r.get("status", ""),
            "discrepancy_categories": r.get("discrepancy_categories", []),
            "report_date": r.get("report_date", ""),
            "due_date": r.get("due_date"),
            "priority": r.get("priority", ""),
            "work_stopped": r.get("work_stopped", False),
            "area_cordoned": r.get("area_cordoned", False),
            "immediate_action_taken": r.get("immediate_action_taken", ""),
            "witness_names": r.get("witness_names", ""),
            "regulation_reference": r.get("regulation_reference", ""),
            "contract_safety_clause": r.get("contract_safety_clause", ""),
            "safety_standard": r.get("safety_standard", ""),
            "cost_impact_amount": r.get("cost_impact_amount", 0),
            "time_impact_days": r.get("time_impact_days", 0),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_safety_violations_list, get_core_safety_violation_detail]
