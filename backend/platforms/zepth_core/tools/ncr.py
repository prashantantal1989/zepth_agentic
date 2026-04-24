"""Zepth Core NCR tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_ncr_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_ncr agent."""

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
    def get_core_ncr_list(
        project_id: str,
        status: Optional[str] = None,
        severity: Optional[str] = None,
        raised_by: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """List NCRs (Non-Conformance Reports) for a project with optional filters.

        Args:
            project_id: The project ID
            status: Filter by status — 'open' / 'closed' / 'under_review'
            severity: Filter by severity — 'critical' / 'major' / 'minor'
            raised_by: Filter by user ID who raised the NCR
            date_from: Start date YYYY-MM-DD
            date_to: End date YYYY-MM-DD
            page: Page number (1-based). Default: 1
            page_size: Items per page. Default: 20.
        """
        pid = int(project_id)
        body: dict = {**_auth_body(), "project_id": pid, "page": page, "page_size": page_size}
        if status:
            body["status"] = status
        if severity:
            body["severity"] = severity
        if raised_by is not None:
            body["raised_by"] = raised_by
        if date_from:
            body["date_from"] = date_from
        if date_to:
            body["date_to"] = date_to

        raw = safe_request(
            "POST", f"{_base}/ncrs/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core NCRs",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list NCRs"}

        data_obj = _data(raw, {})
        items = data_obj.get("records", []) if isinstance(data_obj, dict) else []
        total = data_obj.get("total", 0) if isinstance(data_obj, dict) else 0

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "ncr_number": r.get("ncr_number", ""),
                "title": r.get("title", ""),
                "severity": r.get("severity", ""),
                "status": r.get("status", ""),
                "raised_by": r.get("raised_by", ""),
                "raised_date": r.get("raised_date", ""),
            })

        return {"total": total, "page": page, "page_size": page_size, "ncrs": records}

    @tool
    def get_core_ncr_detail(ncr_id: str) -> dict:
        """Get full details for a single NCR including corrective action and attachments.

        Args:
            ncr_id: Numeric NCR ID
        """
        rid = int(ncr_id)
        raw = safe_request(
            "POST", f"{_base}/ncrs/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core NCR details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch NCR"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        raised_by = r.get("raised_by") or {}
        raised_by_name = raised_by.get("name", "") if isinstance(raised_by, dict) else str(raised_by)

        return {
            "id": r.get("id"),
            "ncr_number": r.get("ncr_number", ""),
            "title": r.get("title", ""),
            "description": r.get("description", ""),
            "severity": r.get("severity", ""),
            "status": r.get("status", ""),
            "raised_by": raised_by_name,
            "raised_date": r.get("raised_date", ""),
            "corrective_action": r.get("corrective_action", ""),
            "due_date": r.get("due_date"),
            "closed_date": r.get("closed_date"),
            "attachments": r.get("attachments", []),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_ncr_list, get_core_ncr_detail]
