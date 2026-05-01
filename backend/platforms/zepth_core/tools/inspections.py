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
        page: int = 0,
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

        # API returns: { "data": [...], "total": N, "page": N, "page_size": N }
        items = raw.get("data", []) if isinstance(raw, dict) else []
        total = raw.get("total", len(items) if isinstance(items, list) else 0)

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "title": r.get("title", ""),
                "inspection_type": r.get("inspection_type", ""),
                "result": r.get("result", ""),
                "status": r.get("status", ""),
                "inspector_name": r.get("inspector_name", ""),
                "inspection_date": r.get("inspection_date", ""),
                "priority": r.get("priority", ""),
                "reference_number": r.get("reference_number", ""),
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

        # API returns: { "data": [...], ... }
        data = raw.get("data", []) if isinstance(raw, dict) else []
        r = data[0] if isinstance(data, list) and data else {}
        r = r if isinstance(r, dict) else {}

        # created_by user info
        user = r.get("users") or {}
        created_by_name = ""
        if isinstance(user, dict):
            created_by_name = f"{user.get('first_name', '')} {user.get('last_name', '')}".strip()

        return {
            "id": r.get("id"),
            "title": r.get("title", ""),
            "inspection_type": r.get("inspection_type", ""),
            "result": r.get("result", ""),
            "status": r.get("status", ""),
            "inspector_name": r.get("inspector_name", ""),
            "inspection_date": r.get("inspection_date", ""),
            "remarks": r.get("remarks", ""),
            "priority": r.get("priority", ""),
            "reference_number": r.get("reference_number", ""),
            "revision": r.get("revision"),
            "grid_ref": r.get("grid_ref", ""),
            "drawing_reference": r.get("drawing_reference", ""),
            "specification_section": r.get("specification_section", ""),
            "contract_clause": r.get("contract_clause", ""),
            "quality_standard": r.get("quality_standard", ""),
            "cost_impact_amount": r.get("cost_impact_amount", 0),
            "time_impact_days": r.get("time_impact_days", 0),
            "checklist_items": r.get("inspection_checklist_items", []),
            "photos": r.get("inspection_photos", []),
            "created_by": created_by_name,
            "created_at": r.get("created_at", ""),
            "approved_at": r.get("approved_at"),
            "completed_at": r.get("completed_at"),
        }

    return [get_core_inspections_list, get_core_inspection_detail]
