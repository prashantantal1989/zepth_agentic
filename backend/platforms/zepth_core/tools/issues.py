"""Zepth Core Issues tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_issues_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_issues agent."""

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
    def get_core_issues_list(
        project_id: str,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        assigned_to: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """List issues for a project with optional filters.

        Args:
            project_id: The project ID
            status: Filter by status — 'open' / 'in_progress' / 'resolved' / 'closed'
            priority: Filter by priority — 'high' / 'medium' / 'low'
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
        if priority:
            body["priority"] = priority
        if assigned_to is not None:
            body["assigned_to"] = assigned_to
        if date_from:
            body["date_from"] = date_from
        if date_to:
            body["date_to"] = date_to

        raw = safe_request(
            "POST", f"{_base}/issues/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core issues",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list issues"}

        data_obj = _data(raw, {})
        items = data_obj.get("records", []) if isinstance(data_obj, dict) else []
        total = data_obj.get("total", 0) if isinstance(data_obj, dict) else 0

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "issue_number": r.get("issue_number", ""),
                "title": r.get("title", ""),
                "priority": r.get("priority", ""),
                "status": r.get("status", ""),
                "assigned_to": r.get("assigned_to", ""),
                "created_date": r.get("created_date", ""),
            })

        return {"total": total, "page": page, "page_size": page_size, "issues": records}

    @tool
    def get_core_issue_detail(issue_id: str) -> dict:
        """Get full details for a single issue.

        Args:
            issue_id: Numeric issue ID
        """
        rid = int(issue_id)
        raw = safe_request(
            "POST", f"{_base}/issues/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core issue details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch issue"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        assigned_to = r.get("assigned_to") or {}
        assigned_name = assigned_to.get("name", "") if isinstance(assigned_to, dict) else str(assigned_to)

        return {
            "id": r.get("id"),
            "issue_number": r.get("issue_number", ""),
            "title": r.get("title", ""),
            "description": r.get("description", ""),
            "priority": r.get("priority", ""),
            "status": r.get("status", ""),
            "assigned_to": assigned_name,
            "location": r.get("location", ""),
            "created_date": r.get("created_date", ""),
            "due_date": r.get("due_date"),
            "resolved_date": r.get("resolved_date"),
            "attachments": r.get("attachments", []),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_issues_list, get_core_issue_detail]
