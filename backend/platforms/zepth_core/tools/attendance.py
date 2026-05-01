"""Zepth Core Attendance tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_attendance_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_attendance agent."""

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
    def get_core_attendance_list(
        project_id: str,
        date: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        trade_id: Optional[int] = None,
        contractor_id: Optional[int] = None,
        page: int = 0,
        page_size: int = 20,
    ) -> dict:
        """List attendance records for a project with optional filters.

        Use for headcount queries, daily manpower, trade-wise attendance summaries.

        Args:
            project_id: The project ID
            date: Specific date YYYY-MM-DD
            date_from: Start date YYYY-MM-DD
            date_to: End date YYYY-MM-DD
            trade_id: Filter by trade/skill ID
            contractor_id: Filter by contractor ID
            page: Page number (1-based). Default: 1
            page_size: Items per page. Default: 20. Use 100 for analytics.
        """
        pid = int(project_id)
        body: dict = {**_auth_body(), "project_id": pid, "page": page, "page_size": page_size}
        if date:
            body["date"] = date
        if date_from:
            body["date_from"] = date_from
        if date_to:
            body["date_to"] = date_to
        if trade_id is not None:
            body["trade_id"] = trade_id
        if contractor_id is not None:
            body["contractor_id"] = contractor_id

        raw = safe_request(
            "POST", f"{_base}/attendance/workerListByProjectId",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core attendance",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list attendance"}

        # API returns: { "data": [...], "total": N }
        items = raw.get("data", []) if isinstance(raw, dict) else []
        total = raw.get("total", len(items) if isinstance(items, list) else 0)

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "date": r.get("date", ""),
                "contractor": r.get("contractor", ""),
                "trade": r.get("trade", ""),
                "headcount": r.get("headcount", 0),
                "check_in": r.get("check_in", ""),
                "check_out": r.get("check_out", ""),
            })

        return {"total": total, "page": page, "page_size": page_size, "attendance": records}

    @tool
    def get_core_attendance_detail(attendance_id: str) -> dict:
        """Get full details for a single attendance record including individual workers.

        Args:
            attendance_id: Numeric attendance record ID
        """
        rid = int(attendance_id)
        raw = safe_request(
            "POST", f"{_base}/attendance/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core attendance details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch attendance record"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        contractor = r.get("contractor") or {}
        contractor_name = contractor.get("name", "") if isinstance(contractor, dict) else str(contractor)

        return {
            "id": r.get("id"),
            "date": r.get("date", ""),
            "contractor": contractor_name,
            "trade": r.get("trade", ""),
            "headcount": r.get("headcount", 0),
            "workers": r.get("workers", []),
            "location": r.get("location", ""),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_attendance_list, get_core_attendance_detail]
