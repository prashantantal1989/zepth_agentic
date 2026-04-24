"""Zepth Core Inspections tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_inspections_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_inspections agent."""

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
    def get_core_inspections_list(
        project_id: str,
        status: Optional[str] = None,
        type_id: Optional[int] = None,
        assigned_to: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """List inspections for a project with optional filters.

        Args:
            project_id: The project ID
            status: Filter by status — 'open' / 'closed' / 'pending'
            type_id: Filter by inspection type ID
            assigned_to: Filter by inspector user ID
            date_from: Start date YYYY-MM-DD
            date_to: End date YYYY-MM-DD
            page: Page number (1-based). Default: 1
            page_size: Items per page. Default: 20. Use 100 for analytics.
        """
        pid = int(project_id)
        body: dict = {**_auth_body(), "project_id": pid, "page": page, "page_size": page_size}
        if status:
            body["status"] = status
        if type_id is not None:
            body["type_id"] = type_id
        if assigned_to is not None:
            body["assigned_to"] = assigned_to
        if date_from:
            body["date_from"] = date_from
        if date_to:
            body["date_to"] = date_to

        raw = safe_request(
            "POST", f"{_base}/inspections/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core inspections",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list inspections"}

        data_obj = _data(raw, {})
        items = data_obj.get("records", []) if isinstance(data_obj, dict) else []
        total = data_obj.get("total", 0) if isinstance(data_obj, dict) else 0

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "title": r.get("title", ""),
                "type": r.get("type", ""),
                "status": r.get("status", ""),
                "assigned_to": r.get("assigned_to", ""),
                "scheduled_date": r.get("scheduled_date", ""),
                "location": r.get("location", ""),
                "created_at": r.get("created_at", ""),
            })

        return {"total": total, "page": page, "page_size": page_size, "inspections": records}

    @tool
    def get_core_inspection_detail(inspection_id: str) -> dict:
        """Get full details for a single inspection including checklist items and attachments.

        Args:
            inspection_id: Numeric inspection ID
        """
        rid = int(inspection_id)
        raw = safe_request(
            "POST", f"{_base}/inspections/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core inspection details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch inspection"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        assigned = r.get("assigned_to") or {}
        if isinstance(assigned, dict):
            assigned_name = assigned.get("name", "")
        else:
            assigned_name = str(assigned)

        return {
            "id": r.get("id"),
            "title": r.get("title", ""),
            "type": r.get("type", ""),
            "status": r.get("status", ""),
            "description": r.get("description", ""),
            "assigned_to": assigned_name,
            "scheduled_date": r.get("scheduled_date", ""),
            "completed_date": r.get("completed_date"),
            "location": r.get("location", ""),
            "checklist_items": r.get("checklist_items", []),
            "attachments": r.get("attachments", []),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_inspections_list, get_core_inspection_detail]
