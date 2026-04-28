"""Zepth Core Tasks (Todo) tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_tasks_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_tasks agent."""

    _base = base_url.rstrip("/")

    def _auth_body() -> dict:
        return {"token": auth.get_valid_token(), "user_id": str(auth.user_id)}

    def _is_error(raw) -> bool:
        if not isinstance(raw, dict):
            return False
        return "error" in raw or raw.get("status") == "error" or raw.get("status") is False

    @tool
    def get_core_tasks_list(
        project_id: str,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        assigned_to: Optional[int] = None,
        plan_id: Optional[int] = None,
    ) -> dict:
        """List tasks (todo items) for a project with optional filters.

        Returns tasks with id, title, description, status, priority, assignee,
        due_date, start_date, tags, checklist progress, and source module.

        Args:
            project_id: The project ID
            status: Filter by status — 'todo' / 'in_progress' / 'done' / 'blocked'
            priority: Filter by priority — 'low' / 'medium' / 'high' / 'critical'
            assigned_to: Filter by assignee user ID
            plan_id: Filter by plan/milestone ID
        """
        pid = int(project_id)
        body: dict = {**_auth_body(), "project_id": pid}
        if status:
            body["status"] = status
        if priority:
            body["priority"] = priority
        if assigned_to is not None:
            body["assigned_to"] = assigned_to
        if plan_id is not None:
            body["plan_id"] = plan_id

        raw = safe_request(
            "POST", f"{_base}/tasks/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core tasks",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list tasks"}

        items = raw.get("data", []) if isinstance(raw, dict) else []

        records = []
        for r in (items if isinstance(items, list) else []):
            checklist = r.get("checklist") or []
            done_count = sum(1 for c in checklist if c.get("done"))
            records.append({
                "id": r.get("id"),
                "title": r.get("title", ""),
                "description": r.get("description", ""),
                "status": r.get("status", ""),
                "priority": r.get("priority", ""),
                "assigned_to": r.get("assignee_name", ""),
                "due_date": r.get("due_date", ""),
                "start_date": r.get("start_date"),
                "tags": r.get("tags", []),
                "checklist_total": len(checklist),
                "checklist_done": done_count,
                "source_module": r.get("source_module"),
                "source_ref": r.get("source_ref", ""),
                "plan_id": r.get("plan_id"),
                "created_at": r.get("created_at", ""),
            })

        # Summary stats
        statuses: dict = {}
        priorities: dict = {}
        for r in records:
            s = r["status"] or "unknown"
            statuses[s] = statuses.get(s, 0) + 1
            p = r["priority"] or "none"
            priorities[p] = priorities.get(p, 0) + 1

        overdue = []
        from datetime import date
        today = date.today().isoformat()
        for r in records:
            if r["due_date"] and r["due_date"] < today and r["status"] not in ("done",):
                overdue.append(r["id"])

        return {
            "total": len(records),
            "summary": {
                "by_status": statuses,
                "by_priority": priorities,
                "overdue_count": len(overdue),
            },
            "tasks": records,
        }

    @tool
    def get_core_task_detail(task_id: str) -> dict:
        """Get full details for a single task including checklist and comments.

        Returns complete task data: description, status, priority, assignee,
        dates, tags, full checklist items, and all task comments.

        Args:
            task_id: Numeric task ID
        """
        tid = int(task_id)
        raw = safe_request(
            "POST", f"{_base}/tasks/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": tid},
            context="fetching core task details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch task"}

        data = raw.get("data", raw) if isinstance(raw, dict) else raw
        r = data[0] if isinstance(data, list) and data else (data if isinstance(data, dict) else {})

        comments = []
        for c in (r.get("task_comments") or []):
            comments.append({
                "id": c.get("id"),
                "comment": c.get("comment", ""),
                "commenter": c.get("commenter_name", ""),
                "created_at": c.get("created_at", ""),
            })

        checklist = r.get("checklist") or []
        done_count = sum(1 for c in checklist if c.get("done"))

        return {
            "id": r.get("id"),
            "title": r.get("title", ""),
            "description": r.get("description", ""),
            "status": r.get("status", ""),
            "priority": r.get("priority", ""),
            "assigned_to": r.get("assignee_name", ""),
            "assigned_by": r.get("creator_name", ""),
            "due_date": r.get("due_date"),
            "start_date": r.get("start_date"),
            "completed_at": r.get("completed_at"),
            "tags": r.get("tags", []),
            "checklist": checklist,
            "checklist_progress": f"{done_count}/{len(checklist)}",
            "source_module": r.get("source_module"),
            "source_ref": r.get("source_ref", ""),
            "plan_id": r.get("plan_id"),
            "comments": comments,
            "created_at": r.get("created_at", ""),
            "updated_at": r.get("updated_at", ""),
        }

    return [get_core_tasks_list, get_core_task_detail]
