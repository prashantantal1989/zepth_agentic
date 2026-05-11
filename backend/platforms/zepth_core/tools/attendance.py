"""Zepth Core Attendance tools — call Express API at :4000."""

from __future__ import annotations

import logging
from datetime import date as _date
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

    def _today_iso() -> str:
        return _date.today().isoformat()

    def _resolve_date(date: Optional[str]) -> str:
        """Default to today when missing/blank. Trim ISO timestamps to YYYY-MM-DD."""
        if not date:
            return _today_iso()
        s = str(date).strip()
        return s[:10] if len(s) >= 10 else s or _today_iso()

    def _fetch_grouped(project_id: int, attendance_on: str) -> dict:
        """Hit /attendance/groupByWorkerTypeListByProjectId.

        Returns the full envelope: { 'data': [companies], 'dashboard_data': {...} }
        or {} on failure.
        """
        raw = safe_request(
            "POST", f"{_base}/attendance/groupByWorkerTypeListByProjectId",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "project_id": project_id, "attendance_on": attendance_on},
            context="fetching grouped attendance by worker type",
        )
        if _is_error(raw):
            return {}
        return raw if isinstance(raw, dict) else {}

    def _walk_workers(companies_raw):
        """Yield (company_dict, trade_name, worker_dict) tuples."""
        for c in companies_raw or []:
            if not isinstance(c, dict):
                continue
            workers_by_trade = c.get("workers") or {}
            if not isinstance(workers_by_trade, dict):
                continue
            for trade_name, workers in workers_by_trade.items():
                for w in workers or []:
                    if isinstance(w, dict):
                        yield c, trade_name, w

    @tool
    def get_core_attendance_summary(project_id: str, date: Optional[str] = None) -> dict:
        """Return count-only attendance numbers for a date.

        USE THIS TOOL for pure-count questions: "how many workers", "how many
        present today", "how many absent", "what's the headcount", "total
        site headcount", "total pay today". Defaults to today's date if none
        is given — DO NOT ask the user for a date when they say "today" or
        nothing at all; just call with date=None.

        Args:
            project_id: The project ID
            date: YYYY-MM-DD (defaults to today)
        """
        pid = int(project_id)
        on = _resolve_date(date)
        raw = _fetch_grouped(pid, on)
        if not raw:
            return {"error": f"Could not fetch attendance for {on}."}

        dashboard = raw.get("dashboard_data") or {}
        companies_raw = raw.get("data") or []

        total_present = int(dashboard.get("total_present", 0) or 0)
        total_absent = int(dashboard.get("total_absent", 0) or 0)

        # Per-company counts
        by_company = []
        for c in companies_raw if isinstance(companies_raw, list) else []:
            if not isinstance(c, dict):
                continue
            present = absent = 0
            for _, _, w in _walk_workers([c]):
                if str(w.get("attendance", "")).lower() == "present":
                    present += 1
                else:
                    absent += 1
            by_company.append({
                "id": c.get("id"),
                "company_name": c.get("company_name", ""),
                "present": present,
                "absent": absent,
                "total": present + absent,
            })

        return {
            "date": on,
            "total_workers": total_present + total_absent,
            "total_present": total_present,
            "total_absent": total_absent,
            "total_pay": dashboard.get("total_pay", 0),
            "currency": dashboard.get("project_currency", ""),
            "by_company": by_company,
        }

    @tool
    def get_core_attendance_board(
        project_id: str,
        date: Optional[str] = None,
        attendance: Optional[str] = None,
    ) -> dict:
        """Visual list of workers grouped by company, with attendance status.

        USE THIS TOOL when the user wants to *see* workers — e.g. "show
        present workers", "list absent workers today", "give me a list of
        today's attendance", "who's on site". Returns a
        worker_attendance_artifact that the UI renders as company cards
        with present / absent badges.

        Defaults to today's date if none is given. DO NOT ask the user for
        a date when they mean today or don't specify one.

        For pure counts (no list), prefer get_core_attendance_summary.

        Args:
            project_id: The project ID
            date: YYYY-MM-DD (defaults to today)
            attendance: Optional filter — 'present' | 'absent' | None for all
        """
        pid = int(project_id)
        on = _resolve_date(date)
        raw = _fetch_grouped(pid, on)
        if not raw:
            return {"error": f"Could not fetch attendance for {on}."}

        dashboard = raw.get("dashboard_data") or {}
        companies_raw = raw.get("data") or []

        filt = (attendance or "").strip().lower()
        if filt not in ("present", "absent"):
            filt = ""  # treat anything else as "no filter"

        total_present = total_absent = 0
        companies_out = []

        for c in companies_raw if isinstance(companies_raw, list) else []:
            if not isinstance(c, dict):
                continue
            comp_present = comp_absent = 0
            workers_out = []
            for _, trade_name, w in _walk_workers([c]):
                status = str(w.get("attendance", "")).lower()
                if status == "present":
                    comp_present += 1
                else:
                    comp_absent += 1
                if filt and status != filt:
                    continue
                workers_out.append({
                    "id": w.get("id"),
                    "worker_name": w.get("worker_name", ""),
                    "worker_type": w.get("worker_type") or trade_name or "",
                    "attendance": status or "absent",
                    "salary_per_shift": w.get("salary_per_shift", 0),
                })

            total_present += comp_present
            total_absent += comp_absent

            # Skip companies that have no workers matching the filter, but
            # always show them if no filter is applied.
            if not filt or workers_out:
                companies_out.append({
                    "id": c.get("id"),
                    "company_name": c.get("company_name", ""),
                    "present": comp_present,
                    "absent": comp_absent,
                    "total": comp_present + comp_absent,
                    "workers": workers_out,
                })

        return {
            "type": "worker_attendance_artifact",
            "project_id": pid,
            "date": on,
            "filter": {"attendance": filt or None},
            "totals": {
                "total_workers": total_present + total_absent,
                "total_present": total_present,
                "total_absent": total_absent,
                "total_pay": dashboard.get("total_pay", 0),
                "currency": dashboard.get("project_currency", ""),
            },
            "companies": companies_out,
        }

    @tool
    def get_core_attendance_list(
        project_id: str,
        date: Optional[str] = None,
        attendance: Optional[str] = None,
    ) -> dict:
        """Plain JSON list of workers for analytical breakdowns where no UI
        rendering is needed (e.g. "headcount per trade for a chart").

        For visual display in chat use get_core_attendance_board instead.
        Defaults to today when no date given.
        """
        pid = int(project_id)
        on = _resolve_date(date)
        raw = _fetch_grouped(pid, on)
        if not raw:
            return {"error": f"Could not fetch attendance for {on}."}

        filt = (attendance or "").strip().lower()
        if filt not in ("present", "absent"):
            filt = ""

        rows = []
        for c, trade_name, w in _walk_workers(raw.get("data") or []):
            status = str(w.get("attendance", "")).lower()
            if filt and status != filt:
                continue
            rows.append({
                "worker_id": w.get("id"),
                "worker_name": w.get("worker_name", ""),
                "worker_type": w.get("worker_type") or trade_name or "",
                "attendance": status or "absent",
                "salary_per_shift": w.get("salary_per_shift", 0),
                "company_id": c.get("id"),
                "company_name": c.get("company_name", ""),
            })

        return {"date": on, "total": len(rows), "workers": rows}

    return [
        get_core_attendance_summary,
        get_core_attendance_board,
        get_core_attendance_list,
    ]
