"""Zepth Core Daily Reports tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_daily_reports_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_daily_reports agent."""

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
    def get_core_daily_reports_list(
        project_id: str,
        status: Optional[str] = None,
        submitted_by: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 0,
        page_size: int = 20,
    ) -> dict:
        """List daily reports for a project with optional filters.

        Args:
            project_id: The project ID
            status: Filter by status — 'draft' / 'submitted' / 'approved'
            submitted_by: Filter by submitter user ID
            date_from: Start date YYYY-MM-DD
            date_to: End date YYYY-MM-DD
            page: Page number (1-based). Default: 1
            page_size: Items per page. Default: 20.
        """
        pid = int(project_id)
        body: dict = {**_auth_body(), "project_id": pid, "page": page, "page_size": page_size}
        if status:
            body["status"] = status
        if submitted_by is not None:
            body["submitted_by"] = submitted_by
        if date_from:
            body["date_from"] = date_from
        if date_to:
            body["date_to"] = date_to

        raw = safe_request(
            "POST", f"{_base}/daily-reports/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core daily reports",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list daily reports"}

        # API returns: { "data": [...], "total": N }
        items = raw.get("data", []) if isinstance(raw, dict) else []
        total = raw.get("total", len(items) if isinstance(items, list) else 0)

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "report_date": r.get("report_date", ""),
                "submitted_by": r.get("submitted_by", ""),
                "weather": r.get("weather", ""),
                "manpower_count": r.get("manpower_count", 0),
                "status": r.get("status", ""),
            })

        return {"total": total, "page": page, "page_size": page_size, "daily_reports": records}

    @tool
    def get_core_daily_report_detail(report_id: str) -> dict:
        """Get full details for a single daily report including manpower breakdown and activities.

        Args:
            report_id: Numeric daily report ID
        """
        rid = int(report_id)
        raw = safe_request(
            "POST", f"{_base}/daily-reports/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core daily report details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch daily report"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        submitted_by = r.get("submitted_by") or {}
        submitted_by_name = submitted_by.get("name", "") if isinstance(submitted_by, dict) else str(submitted_by)

        return {
            "id": r.get("id"),
            "report_date": r.get("report_date", ""),
            "submitted_by": submitted_by_name,
            "weather": r.get("weather", ""),
            "temperature": r.get("temperature", ""),
            "manpower": r.get("manpower", []),
            "activities_completed": r.get("activities_completed", []),
            "issues_reported": r.get("issues_reported", 0),
            "status": r.get("status", ""),
            "remarks": r.get("remarks", ""),
            "attachments": r.get("attachments", []),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_daily_reports_list, get_core_daily_report_detail]
