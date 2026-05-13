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
        # Each row already includes joined relations:
        #   workers: { id, worker_name, company_name }
        #   activities: { id, activity_name }
        # The previous version of this tool read non-existent keys like
        # ``r["worker"]`` / ``r["date"]`` which is why the LLM only saw id+status.
        items = raw.get("data", []) if isinstance(raw, dict) else []
        total = raw.get("total", len(items) if isinstance(items, list) else 0)

        def _hours(v) -> float:
            try:
                return float(v) if v is not None else 0.0
            except (TypeError, ValueError):
                return 0.0

        records = []
        counts_by_status: dict[str, int] = {}
        for r in (items if isinstance(items, list) else []):
            if not isinstance(r, dict):
                continue
            worker_obj = r.get("workers") if isinstance(r.get("workers"), dict) else {}
            activity_obj = r.get("activities") if isinstance(r.get("activities"), dict) else {}
            reg = _hours(r.get("hours_regular"))
            ot = _hours(r.get("hours_overtime"))
            brk = _hours(r.get("break_hours"))
            status_v = r.get("status", "") or ""
            counts_by_status[status_v] = counts_by_status.get(status_v, 0) + 1
            records.append({
                "id": r.get("id"),
                "reference_number": r.get("reference_number", ""),
                "work_date": r.get("work_date", ""),
                "worker_id": r.get("worker_id"),
                "worker_name": worker_obj.get("worker_name", "") if isinstance(worker_obj, dict) else "",
                "company_name": worker_obj.get("company_name", "") if isinstance(worker_obj, dict) else "",
                "activity_id": r.get("activity_id"),
                "activity_name": activity_obj.get("activity_name", "") if isinstance(activity_obj, dict) else "",
                "hours_regular": reg,
                "hours_overtime": ot,
                "break_hours": brk,
                "total_hours": round(reg + ot - brk, 2),
                "cost_code": r.get("cost_code", "") or "",
                "rate_type": r.get("rate_type", "") or "",
                "is_billable": bool(r.get("is_billable", False)),
                "description": r.get("description", "") or "",
                "status": status_v,
                "created_at": r.get("created_at", "") or "",
                "approved_by": r.get("approved_by"),
                "approved_at": r.get("approved_at", "") or "",
            })

        # Emit a structured artifact so the frontend can render a rich timecard
        # list card (parallel to photo_gallery / issue_list / worker_attendance).
        # routes.py looks for "type" ending in "_artifact" and lifts it.
        return {
            "type": "timecard_list_artifact",
            "project_id": pid,
            "filter": {
                "status": status or None,
                "worker_id": worker_id,
                "contractor_id": contractor_id,
                "date_from": date_from,
                "date_to": date_to,
            },
            "total_timecards": total,
            "total_in_view": len(records),
            "page": page,
            "page_size": page_size,
            "counts_by_status": counts_by_status,
            "timecards": records,
        }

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
