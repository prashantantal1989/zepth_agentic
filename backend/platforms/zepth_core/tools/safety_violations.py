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
        page: int = 1,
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

        data_obj = _data(raw, {})
        items = data_obj.get("records", []) if isinstance(data_obj, dict) else []
        total = data_obj.get("total", 0) if isinstance(data_obj, dict) else 0

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "violation_number": r.get("violation_number", ""),
                "title": r.get("title", ""),
                "type": r.get("type", ""),
                "status": r.get("status", ""),
                "reported_by": r.get("reported_by", ""),
                "reported_date": r.get("reported_date", ""),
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

        reported_by = r.get("reported_by") or {}
        reported_by_name = reported_by.get("name", "") if isinstance(reported_by, dict) else str(reported_by)

        return {
            "id": r.get("id"),
            "violation_number": r.get("violation_number", ""),
            "title": r.get("title", ""),
            "description": r.get("description", ""),
            "type": r.get("type", ""),
            "status": r.get("status", ""),
            "reported_by": reported_by_name,
            "reported_date": r.get("reported_date", ""),
            "resolved_date": r.get("resolved_date"),
            "action_taken": r.get("action_taken", ""),
            "attachments": r.get("attachments", []),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_safety_violations_list, get_core_safety_violation_detail]
