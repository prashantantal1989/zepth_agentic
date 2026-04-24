"""Zepth Core Meeting Minutes tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.config import get_settings
from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_meeting_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_meeting_minutes agent."""

    _base = get_settings().core_api_base_url.rstrip("/")

    def _auth_body() -> dict:
        return {"token": auth.get_valid_token(), "user_id": str(auth.user_id)}

    def _is_error(raw) -> bool:
        if not isinstance(raw, dict):
            return False
        return "error" in raw or raw.get("status") == "error"

    def _data(raw, default):
        if isinstance(raw, dict) and "data" in raw:
            return raw["data"]
        return default

    def _pagination_total(raw) -> int:
        if isinstance(raw, dict):
            pg = raw.get("pagination")
            if isinstance(pg, dict):
                return pg.get("total", 0)
            return raw.get("total", 0)
        return 0

    # ── Tool 1 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_meeting_list(
        project_id: str,
        page: int = 0,
        page_size: int = 20,
    ) -> dict:
        """List meeting minutes for a project.

        Use to browse all meetings, find recent meetings, or count meetings.

        Args:
            project_id: The Zepth Core project ID (e.g., '2')
            page: Page number (0-based). Default: 0
            page_size: Items per page. Default: 20
        """
        pid = int(project_id)
        body: dict = {
            **_auth_body(),
            "project_id": pid,
            "page": page,
            "page_size": page_size,
        }

        raw = safe_request(
            "POST", f"{_base}/meetings/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core meetings",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list meetings"}

        items = _data(raw, [])
        total = _pagination_total(raw)

        meetings = []
        for m in (items if isinstance(items, list) else []):
            meetings.append({
                "id": m.get("id"),
                "reference_number": m.get("reference_number", ""),
                "title": m.get("title", ""),
                "meeting_date": m.get("meeting_date", ""),
                "location": m.get("location", ""),
                "status": m.get("status", ""),
                "created_at": m.get("created_at", ""),
                "attendee_count": m.get("attendee_count", 0),
                "action_item_count": m.get("action_item_count", 0),
            })

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "meetings": meetings,
        }

    # ── Tool 2 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_meeting_detail(meeting_id: str) -> dict:
        """Get full details for a single meeting including agenda, minutes, attendees, and action items.

        Args:
            meeting_id: Numeric meeting ID (e.g., '15')
        """
        mid = int(meeting_id)
        raw = safe_request(
            "POST", f"{_base}/meetings/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": mid},
            context="fetching core meeting details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch meeting"}

        payload = _data(raw, raw)
        if isinstance(payload, list) and payload:
            payload = payload[0]
        m = payload if isinstance(payload, dict) else {}

        attendees = []
        for a in (m.get("meeting_attendees") or []):
            attendees.append({
                "user_id": a.get("user_id"),
                "name": a.get("name", ""),
                "company": a.get("company", ""),
                "role": a.get("role", ""),
            })

        action_items = []
        for item in (m.get("meeting_action_items") or []):
            action_items.append({
                "id": item.get("id"),
                "description": item.get("description", ""),
                "assigned_to": item.get("assigned_to"),
                "due_date": item.get("due_date", ""),
                "status": item.get("status", ""),
                "created_at": item.get("created_at", ""),
            })

        return {
            "id": m.get("id"),
            "reference_number": m.get("reference_number", ""),
            "title": m.get("title", ""),
            "meeting_date": m.get("meeting_date", ""),
            "location": m.get("location", ""),
            "agenda": m.get("agenda", ""),
            "minutes": m.get("minutes", ""),
            "status": m.get("status", ""),
            "created_at": m.get("created_at", ""),
            "attendees": attendees,
            "action_items": action_items,
        }

    return [
        get_core_meeting_list,
        get_core_meeting_detail,
    ]
