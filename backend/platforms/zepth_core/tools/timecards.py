"""Zepth Core Timecards tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_timecards_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_timecards agent."""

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
    def get_core_timecards_list(
        project_id: str,
        status: Optional[str] = None,
        worker_id: Optional[int] = None,
        contractor_id: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 0,
        page_size: int = 20,
    ) -> dict:
        """List timecards for a project with optional filters.

        Args:
            project_id: The project ID
            status: Filter by status — 'draft' / 'submitted' / 'approved'
            worker_id: Filter by worker/user ID
            contractor_id: Filter by contractor ID
            date_from: Start date YYYY-MM-DD
            date_to: End date YYYY-MM-DD
            page: Page number (1-based). Default: 1
            page_size: Items per page. Default: 20.
        """
        pid = int(project_id)
        body: dict = {**_auth_body(), "project_id": pid, "page": page, "page_size": page_size}
        if status:
            body["status"] = status
        if worker_id is not None:
            body["worker_id"] = worker_id
        if contractor_id is not None:
            body["contractor_id"] = contractor_id
        if date_from:
            body["date_from"] = date_from
        if date_to:
            body["date_to"] = date_to

        raw = safe_request(
            "POST", f"{_base}/timecards/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core timecards",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list timecards"}

        # API returns: { "data": [...], "total": N }
        items = raw.get("data", []) if isinstance(raw, dict) else []
        total = raw.get("total", len(items) if isinstance(items, list) else 0)

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "worker": r.get("worker", ""),
                "contractor": r.get("contractor", ""),
                "date": r.get("date", ""),
                "regular_hours": r.get("regular_hours", 0),
                "overtime_hours": r.get("overtime_hours", 0),
                "status": r.get("status", ""),
            })

        return {"total": total, "page": page, "page_size": page_size, "timecards": records}

    @tool
    def get_core_timecard_detail(timecard_id: str) -> dict:
        """Get full details for a single timecard including approval info.

        Args:
            timecard_id: Numeric timecard ID
        """
        rid = int(timecard_id)
        raw = safe_request(
            "POST", f"{_base}/timecards/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core timecard details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch timecard"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        worker = r.get("worker") or {}
        worker_name = worker.get("name", "") if isinstance(worker, dict) else str(worker)
        contractor = r.get("contractor") or {}
        contractor_name = contractor.get("name", "") if isinstance(contractor, dict) else str(contractor)
        approved_by = r.get("approved_by") or {}
        approved_by_name = approved_by.get("name", "") if isinstance(approved_by, dict) else str(approved_by)

        return {
            "id": r.get("id"),
            "worker": worker_name,
            "contractor": contractor_name,
            "date": r.get("date", ""),
            "regular_hours": r.get("regular_hours", 0),
            "overtime_hours": r.get("overtime_hours", 0),
            "total_hours": r.get("total_hours", 0),
            "activity": r.get("activity", ""),
            "status": r.get("status", ""),
            "approved_by": approved_by_name,
            "created_at": r.get("created_at", ""),
        }

    return [get_core_timecards_list, get_core_timecard_detail]
