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
        # Each row already includes a joined ``users`` relation (first/last
        # name of created_by). The previous version of this tool read
        # non-existent keys (``weather``, ``submitted_by``, ``manpower_count``)
        # so the LLM only saw id, report_date and status.
        items = raw.get("data", []) if isinstance(raw, dict) else []
        total = raw.get("total", len(items) if isinstance(items, list) else 0)

        records = []
        counts_by_status: dict[str, int] = {}
        for r in (items if isinstance(items, list) else []):
            if not isinstance(r, dict):
                continue
            user_obj = r.get("users") if isinstance(r.get("users"), dict) else {}
            first = (user_obj or {}).get("first_name", "") if isinstance(user_obj, dict) else ""
            last = (user_obj or {}).get("last_name", "") if isinstance(user_obj, dict) else ""
            submitted_by_name = (f"{first} {last}").strip()
            status_v = r.get("status", "") or ""
            counts_by_status[status_v] = counts_by_status.get(status_v, 0) + 1
            records.append({
                "id": r.get("id"),
                "reference_number": r.get("reference_number", "") or "",
                "title": r.get("title", "") or "",
                "description": r.get("description", "") or "",
                "report_date": r.get("report_date", "") or "",
                "status": status_v,
                "weather_condition": r.get("weather_condition", "") or "",
                "temperature": r.get("temperature"),
                "priority": r.get("priority", "") or "",
                "delays": r.get("delays", "") or "",
                "created_by": r.get("created_by"),
                "submitted_by_name": submitted_by_name,
                "created_at": r.get("created_at", "") or "",
                "updated_at": r.get("updated_at", "") or "",
            })

        # Emit a structured artifact so the frontend renders a rich daily
        # report list card (parallel to timecard_list / photo_gallery / etc.).
        return {
            "type": "daily_report_list_artifact",
            "project_id": pid,
            "filter": {
                "status": status or None,
                "submitted_by": submitted_by,
                "date_from": date_from,
                "date_to": date_to,
            },
            "total_reports": total,
            "total_in_view": len(records),
            "page": page,
            "page_size": page_size,
            "counts_by_status": counts_by_status,
            "daily_reports": records,
        }

    @tool
    def get_core_daily_report_detail(
        report_id: Optional[str] = None,
        reference_number: Optional[str] = None,
        project_id: Optional[str] = None,
    ) -> dict:
        """Get full details for a single daily report.

        Either ``report_id`` (numeric, preferred when known) or
        ``reference_number`` (e.g. "DR-20260414") may be provided. If only
        the reference number is given, the tool first looks up the matching
        ID via the daily-reports list endpoint (which is scoped to a
        project), then fetches details.

        Args:
            report_id: Numeric daily report ID. Use this when the ID is
                already known (e.g. when the user clicked a row in a
                previous list response).
            reference_number: Human-facing reference like "DR-20260414".
                Pass this when the user only knows the reference and not
                the internal ID. ``project_id`` must also be supplied so
                the lookup is correctly scoped.
            project_id: The active project ID. Required only when looking
                up by ``reference_number``.
        """
        # 1. Resolve to a numeric ID.
        rid: Optional[int] = None
        if report_id is not None and str(report_id).strip():
            try:
                rid = int(report_id)
            except (TypeError, ValueError):
                # LLM may have passed a reference into report_id by mistake.
                if not reference_number:
                    reference_number = str(report_id).strip()

        if rid is None and reference_number:
            if not project_id:
                return {
                    "error": (
                        "project_id is required when looking up a daily "
                        "report by reference_number"
                    )
                }
            try:
                pid = int(project_id)
            except (TypeError, ValueError):
                return {"error": f"Invalid project_id: {project_id}"}

            list_raw = safe_request(
                "POST", f"{_base}/daily-reports/list",
                headers=auth.get_auth_headers(),
                json={**_auth_body(), "project_id": pid, "page": 0, "page_size": 200},
                context="looking up daily report by reference",
            )
            if _is_error(list_raw):
                return list_raw if isinstance(list_raw, dict) else {
                    "error": "Failed to look up daily report by reference"
                }
            items = list_raw.get("data", []) if isinstance(list_raw, dict) else []
            ref_lower = reference_number.lower().strip()
            for it in items:
                if isinstance(it, dict) and str(it.get("reference_number", "")).lower() == ref_lower:
                    rid = it.get("id")
                    break
            if rid is None:
                return {"error": f"No daily report found with reference number {reference_number}"}

        if rid is None:
            return {"error": "Either report_id or reference_number must be provided"}

        # 2. Fetch the details by ID.
        raw = safe_request(
            "POST", f"{_base}/daily-reports/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": int(rid)},
            context="fetching core daily report details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch daily report"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        # 3. Shape the response using the ACTUAL Express field names. The
        # previous version read non-existent keys (``weather``,
        # ``submitted_by`` as a dict, ``manpower``, ``activities_completed``)
        # which is why the LLM only ever saw blanks. The Express ``getById``
        # joins users, workforce, work_summary, work_executed, materials,
        # equipment, photos, and attachments.
        user_obj = r.get("users") if isinstance(r.get("users"), dict) else {}
        first = (user_obj or {}).get("first_name", "") if isinstance(user_obj, dict) else ""
        last = (user_obj or {}).get("last_name", "") if isinstance(user_obj, dict) else ""
        submitted_by_name = (f"{first} {last}").strip()

        def _list(key: str) -> list:
            v = r.get(key)
            return v if isinstance(v, list) else []

        workforce = _list("daily_report_workforce")
        work_summary = _list("daily_report_work_summary")
        materials_received = _list("daily_report_materials_received")
        materials_required = _list("daily_report_materials_required")
        material_delivery = _list("daily_report_material_delivery")
        equipment = _list("daily_report_equipment")
        work_executed = _list("daily_report_work_executed")
        photos = _list("daily_report_photos")
        attachments = _list("daily_report_attachments")

        try:
            total_manpower = sum(
                int(w.get("count") or 0)
                for w in workforce
                if isinstance(w, dict)
            )
        except (TypeError, ValueError):
            total_manpower = 0

        return {
            "id": r.get("id"),
            "reference_number": r.get("reference_number", "") or "",
            "title": r.get("title", "") or "",
            "description": r.get("description", "") or "",
            "report_date": r.get("report_date", "") or "",
            "status": r.get("status", "") or "",
            "weather_condition": r.get("weather_condition", "") or "",
            "temperature": r.get("temperature"),
            "priority": r.get("priority", "") or "",
            "delays": r.get("delays", "") or "",
            "site_working_hours": r.get("site_working_hours", "") or "",
            "safety_observations": r.get("safety_observations", "") or "",
            "delays_incidents": r.get("delays_incidents", "") or "",
            "defects_identified": r.get("defects_identified", "") or "",
            "visitors": r.get("visitors", "") or "",
            "forecast_next_day": r.get("forecast_next_day", "") or "",
            "submitted_by_name": submitted_by_name,
            "created_at": r.get("created_at", "") or "",
            "approved_by": r.get("approved_by"),
            "approved_at": r.get("approved_at", "") or "",
            "revision": r.get("revision", 0),
            "total_manpower": total_manpower,
            "workforce": workforce,
            "work_summary": work_summary,
            "materials_received": materials_received,
            "materials_required": materials_required,
            "material_delivery": material_delivery,
            "equipment": equipment,
            "work_executed": work_executed,
            "photos_count": len(photos),
            "attachments_count": len(attachments),
        }

    return [get_core_daily_reports_list, get_core_daily_report_detail]
