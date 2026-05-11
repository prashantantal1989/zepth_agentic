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

    def _fetch_home_data(project_id: int) -> dict:
        """Call /punchlist/prepareHomeData and return the parsed `data` dict.

        The endpoint returns a tabbed shape:
            { "data": { "tabs": [{id, name, color_code, data: [issues...]}, ...],
                        "tab_tasks": {...} } }
        """
        raw = safe_request(
            "POST", f"{_base}/punchlist/prepareHomeData",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "project_id": project_id},
            context="fetching core issues home data",
        )
        if _is_error(raw):
            return {}
        data = _data(raw, {})
        return data if isinstance(data, dict) else {}

    def _issue_record(r: dict) -> dict:
        if not isinstance(r, dict):
            return {}
        # form_data is heavy and only used in the detail tool; strip it for list views
        return {
            "id": r.get("id"),
            "reference_id": r.get("reference_id", ""),
            "title": r.get("title", ""),
            "description": r.get("description", ""),
            "status": r.get("status", ""),
            "color_code": r.get("color_code", ""),
            "priority": r.get("priority", ""),
            "severity": r.get("severity", ""),
            "assigned_to": r.get("assigned_to"),
            "due_date": r.get("due_date"),
            "created_at": r.get("created_at", ""),
            "updated_at": r.get("updated_at", ""),
            "cost_impact_amount": r.get("cost_impact_amount", 0),
            "cost_impact_currency": r.get("cost_impact_currency", "USD"),
        }

    @tool
    def get_core_issues_summary(project_id: str) -> dict:
        """Return total counts of issues grouped by status.

        USE THIS TOOL for pure-count questions: "how many open issues",
        "how many issues are there", "give me a status breakdown".
        Returns counts only — no per-issue list. Cheap and fast.

        Args:
            project_id: The project ID
        """
        pid = int(project_id)
        data = _fetch_home_data(pid)
        tabs = data.get("tabs", []) if isinstance(data, dict) else []

        counts: dict = {}
        total = 0
        for tab in tabs if isinstance(tabs, list) else []:
            if not isinstance(tab, dict):
                continue
            status_id = tab.get("id") or tab.get("name", "").lower().replace(" ", "_")
            issues = tab.get("data", []) if isinstance(tab.get("data"), list) else []
            counts[status_id] = len(issues)
            total += len(issues)

        return {
            "project_id": pid,
            "total_issues": total,
            "counts_by_status": counts,
        }

    @tool
    def get_core_issues_board(
        project_id: str,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        per_status_limit: int = 10,
    ) -> dict:
        """Fetch issues grouped by status tab and render them as a board.

        USE THIS TOOL when the user wants to *see* issues — e.g. "show open
        issues", "list all issues", "show high-priority issues", "what
        issues do we have". Returns an issue_list_artifact that the UI
        renders as priority-coded cards grouped by status tab.

        For pure counts (no list), prefer get_core_issues_summary instead.

        Args:
            project_id: The project ID
            status: Optional filter — 'open' / 'in_progress' / 'resolved' / 'closed'
            priority: Optional filter — 'low' / 'medium' / 'high' / 'critical'
            per_status_limit: Max issues per status tab (default 10, hard cap 50)
        """
        pid = int(project_id)
        capped = max(1, min(int(per_status_limit or 10), 50))
        data = _fetch_home_data(pid)
        raw_tabs = data.get("tabs", []) if isinstance(data, dict) else []

        tabs_out = []
        counts_by_status: dict = {}
        total_all = 0
        total_filtered = 0

        for tab in raw_tabs if isinstance(raw_tabs, list) else []:
            if not isinstance(tab, dict):
                continue
            tab_id = tab.get("id") or ""
            tab_issues = tab.get("data", []) if isinstance(tab.get("data"), list) else []
            counts_by_status[tab_id] = len(tab_issues)
            total_all += len(tab_issues)

            # Skip tabs that don't match the status filter
            if status and tab_id != status:
                continue

            # Apply priority filter inside the tab
            filtered = tab_issues
            if priority:
                filtered = [i for i in tab_issues if isinstance(i, dict) and i.get("priority") == priority]

            total_filtered += len(filtered)
            tabs_out.append({
                "id": tab_id,
                "name": tab.get("name", ""),
                "color_code": tab.get("color_code", ""),
                "total": len(filtered),
                "issues": [_issue_record(i) for i in filtered[:capped]],
            })

        return {
            "type": "issue_list_artifact",
            "project_id": pid,
            "filter": {"status": status, "priority": priority},
            "total_issues": total_all,
            "total_in_view": total_filtered,
            "counts_by_status": counts_by_status,
            "per_status_limit": capped,
            "tabs": tabs_out,
        }

    @tool
    def get_core_issues_list(
        project_id: str,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        assigned_to: Optional[int] = None,
        page_size: int = 20,
    ) -> dict:
        """Plain-text list of issues for analytical questions where no UI
        rendering is needed (e.g. "list overdue issues by assignee" with
        downstream chart generation).

        For visual display in chat use get_core_issues_board instead.

        Args:
            project_id: The project ID
            status: Filter by status — 'open' / 'in_progress' / 'resolved' / 'closed'
            priority: Filter by priority — 'low' / 'medium' / 'high' / 'critical'
            assigned_to: Filter by assigned user ID
            page_size: Items returned. Default: 20.
        """
        pid = int(project_id)
        data = _fetch_home_data(pid)
        raw_tabs = data.get("tabs", []) if isinstance(data, dict) else []

        all_issues = []
        for tab in raw_tabs if isinstance(raw_tabs, list) else []:
            if not isinstance(tab, dict):
                continue
            for r in tab.get("data", []) if isinstance(tab.get("data"), list) else []:
                if not isinstance(r, dict):
                    continue
                if status and r.get("status") != status:
                    continue
                if priority and r.get("priority") != priority:
                    continue
                if assigned_to is not None and r.get("assigned_to") != int(assigned_to):
                    continue
                all_issues.append(_issue_record(r))

        return {
            "total": len(all_issues),
            "issues": all_issues[:max(1, int(page_size or 20))],
        }

    def _build_detail(r: dict) -> dict:
        if not isinstance(r, dict):
            return {"error": "Issue not found"}
        assigned_to = r.get("assigned_to") or {}
        assigned_name = (
            assigned_to.get("name", "")
            if isinstance(assigned_to, dict)
            else str(assigned_to) if assigned_to is not None else ""
        )
        return {
            "id": r.get("id"),
            "reference_id": r.get("reference_id", ""),
            "title": r.get("title", ""),
            "description": r.get("description", ""),
            "priority": r.get("priority", ""),
            "status": r.get("status", ""),
            "assigned_to": assigned_name,
            "due_date": r.get("due_date"),
            "closed_at": r.get("closed_at"),
            "root_cause": r.get("root_cause", ""),
            "cost_impact_amount": r.get("cost_impact_amount", 0),
            "cost_impact_currency": r.get("cost_impact_currency", "USD"),
            "created_at": r.get("created_at", ""),
            "updated_at": r.get("updated_at", ""),
        }

    @tool
    def get_core_issue_detail(issue_id: str, project_id: Optional[str] = None) -> dict:
        """Get full details for a single issue.

        Accepts EITHER a numeric internal id (e.g. "61") OR a human-facing
        reference_id (e.g. "ISS-006", "CBM-001-ZCC-ISS-00074"). When given a
        reference_id, also pass project_id so we can search for it.

        Args:
            issue_id: Numeric issue ID or reference_id string
            project_id: Required when issue_id is a reference_id (non-numeric)
        """
        raw_id = str(issue_id).strip()
        if not raw_id:
            return {"error": "issue_id is required"}

        # Numeric internal id → direct GET
        if raw_id.isdigit():
            rid = int(raw_id)
            raw = safe_request(
                "GET", f"{_base}/punchlist/{rid}",
                headers=auth.get_auth_headers(),
                context="fetching core issue details by id",
            )
            if not _is_error(raw):
                r = _data(raw, raw)
                if isinstance(r, list) and r:
                    r = r[0]
                if isinstance(r, dict) and r:
                    return _build_detail(r)
            # Fall through to reference_id search if numeric lookup failed.

        # Reference_id (or numeric fallback) → search the project's home data
        if not project_id:
            return {
                "error": (
                    f"Issue '{raw_id}' looks like a reference_id, not a numeric id. "
                    f"Pass project_id so I can search for it."
                )
            }

        try:
            pid = int(project_id)
        except (TypeError, ValueError):
            return {"error": f"Invalid project_id: {project_id!r}"}

        data = _fetch_home_data(pid)
        raw_tabs = data.get("tabs", []) if isinstance(data, dict) else []

        target = raw_id.lower()
        for tab in raw_tabs if isinstance(raw_tabs, list) else []:
            if not isinstance(tab, dict):
                continue
            for r in tab.get("data", []) if isinstance(tab.get("data"), list) else []:
                if not isinstance(r, dict):
                    continue
                if str(r.get("reference_id", "")).lower() == target:
                    return _build_detail(r)
                if str(r.get("id", "")) == raw_id:
                    return _build_detail(r)

        return {"error": f"Issue '{raw_id}' was not found in project {pid}."}

    return [
        get_core_issues_summary,
        get_core_issues_board,
        get_core_issues_list,
        get_core_issue_detail,
    ]
