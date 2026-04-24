"""Zepth Core Toolbox Meetings tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_toolbox_meetings_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_toolbox_meetings agent."""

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
    def get_core_toolbox_meetings_list(
        project_id: str,
        conducted_by: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """List toolbox meetings for a project with optional filters.

        Args:
            project_id: The project ID
            conducted_by: Filter by conductor user ID
            date_from: Start date YYYY-MM-DD
            date_to: End date YYYY-MM-DD
            page: Page number (1-based). Default: 1
            page_size: Items per page. Default: 20.
        """
        pid = int(project_id)
        body: dict = {**_auth_body(), "project_id": pid, "page": page, "page_size": page_size}
        if conducted_by is not None:
            body["conducted_by"] = conducted_by
        if date_from:
            body["date_from"] = date_from
        if date_to:
            body["date_to"] = date_to

        raw = safe_request(
            "POST", f"{_base}/toolbox-meetings/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core toolbox meetings",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list toolbox meetings"}

        data_obj = _data(raw, {})
        items = data_obj.get("records", []) if isinstance(data_obj, dict) else []
        total = data_obj.get("total", 0) if isinstance(data_obj, dict) else 0

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "title": r.get("title", ""),
                "topic": r.get("topic", ""),
                "conducted_by": r.get("conducted_by", ""),
                "date": r.get("date", ""),
                "attendees_count": r.get("attendees_count", 0),
            })

        return {"total": total, "page": page, "page_size": page_size, "toolbox_meetings": records}

    @tool
    def get_core_toolbox_meeting_detail(meeting_id: str) -> dict:
        """Get full details for a single toolbox meeting including attendees.

        Args:
            meeting_id: Numeric toolbox meeting ID
        """
        rid = int(meeting_id)
        raw = safe_request(
            "POST", f"{_base}/toolbox-meetings/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core toolbox meeting details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch toolbox meeting"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        conducted_by = r.get("conducted_by") or {}
        conducted_by_name = conducted_by.get("name", "") if isinstance(conducted_by, dict) else str(conducted_by)

        return {
            "id": r.get("id"),
            "title": r.get("title", ""),
            "topic": r.get("topic", ""),
            "description": r.get("description", ""),
            "conducted_by": conducted_by_name,
            "date": r.get("date", ""),
            "start_time": r.get("start_time", ""),
            "end_time": r.get("end_time", ""),
            "location": r.get("location", ""),
            "attendees": r.get("attendees", []),
            "attachments": r.get("attachments", []),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_toolbox_meetings_list, get_core_toolbox_meeting_detail]
