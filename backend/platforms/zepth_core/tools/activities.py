"""Zepth Core Activities tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_activities_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_activities agent."""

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
    def get_core_activities_list(
        project_id: str,
        status: Optional[str] = None,
        discipline_id: Optional[int] = None,
        assigned_to: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """List site activities for a project with optional filters.

        Args:
            project_id: The project ID
            status: Filter by status — 'not_started' / 'in_progress' / 'completed'
            discipline_id: Filter by discipline ID
            assigned_to: Filter by assigned user ID
            date_from: Start date YYYY-MM-DD
            date_to: End date YYYY-MM-DD
            page: Page number (1-based). Default: 1
            page_size: Items per page. Default: 20.
        """
        pid = int(project_id)
        body: dict = {**_auth_body(), "project_id": pid, "page": page, "page_size": page_size}
        if status:
            body["status"] = status
        if discipline_id is not None:
            body["discipline_id"] = discipline_id
        if assigned_to is not None:
            body["assigned_to"] = assigned_to
        if date_from:
            body["date_from"] = date_from
        if date_to:
            body["date_to"] = date_to

        raw = safe_request(
            "POST", f"{_base}/activities/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core activities",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list activities"}

        data_obj = _data(raw, {})
        items = data_obj.get("records", []) if isinstance(data_obj, dict) else []
        total = data_obj.get("total", 0) if isinstance(data_obj, dict) else 0

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "title": r.get("title", ""),
                "discipline": r.get("discipline", ""),
                "status": r.get("status", ""),
                "progress": r.get("progress", 0),
                "assigned_to": r.get("assigned_to", ""),
                "start_date": r.get("start_date", ""),
                "end_date": r.get("end_date", ""),
            })

        return {"total": total, "page": page, "page_size": page_size, "activities": records}

    @tool
    def get_core_activity_detail(activity_id: str) -> dict:
        """Get full details for a single site activity.

        Args:
            activity_id: Numeric activity ID
        """
        rid = int(activity_id)
        raw = safe_request(
            "POST", f"{_base}/activities/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core activity details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch activity"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        assigned_to = r.get("assigned_to") or {}
        assigned_name = assigned_to.get("name", "") if isinstance(assigned_to, dict) else str(assigned_to)

        return {
            "id": r.get("id"),
            "title": r.get("title", ""),
            "discipline": r.get("discipline", ""),
            "status": r.get("status", ""),
            "progress": r.get("progress", 0),
            "description": r.get("description", ""),
            "assigned_to": assigned_name,
            "start_date": r.get("start_date", ""),
            "end_date": r.get("end_date", ""),
            "location": r.get("location", ""),
            "attachments": r.get("attachments", []),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_activities_list, get_core_activity_detail]
