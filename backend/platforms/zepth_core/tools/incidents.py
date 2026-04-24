"""Zepth Core Incidents tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_incidents_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_incidents agent."""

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
    def get_core_incidents_list(
        project_id: str,
        status: Optional[str] = None,
        severity: Optional[str] = None,
        reported_by: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """List incidents for a project with optional filters.

        Args:
            project_id: The project ID
            status: Filter by status — 'open' / 'investigating' / 'closed'
            severity: Filter by severity — 'fatal' / 'major' / 'minor' / 'near_miss'
            reported_by: Filter by reporter user ID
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
        if reported_by is not None:
            body["reported_by"] = reported_by
        if date_from:
            body["date_from"] = date_from
        if date_to:
            body["date_to"] = date_to

        raw = safe_request(
            "POST", f"{_base}/incidents/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core incidents",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list incidents"}

        data_obj = _data(raw, {})
        items = data_obj.get("records", []) if isinstance(data_obj, dict) else []
        total = data_obj.get("total", 0) if isinstance(data_obj, dict) else 0

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "incident_number": r.get("incident_number", ""),
                "title": r.get("title", ""),
                "severity": r.get("severity", ""),
                "status": r.get("status", ""),
                "reported_by": r.get("reported_by", ""),
                "incident_date": r.get("incident_date", ""),
            })

        return {"total": total, "page": page, "page_size": page_size, "incidents": records}

    @tool
    def get_core_incident_detail(incident_id: str) -> dict:
        """Get full details for a single incident including persons involved and corrective actions.

        Args:
            incident_id: Numeric incident ID
        """
        rid = int(incident_id)
        raw = safe_request(
            "POST", f"{_base}/incidents/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core incident details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch incident"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        reported_by = r.get("reported_by") or {}
        reported_by_name = reported_by.get("name", "") if isinstance(reported_by, dict) else str(reported_by)

        return {
            "id": r.get("id"),
            "incident_number": r.get("incident_number", ""),
            "title": r.get("title", ""),
            "description": r.get("description", ""),
            "severity": r.get("severity", ""),
            "status": r.get("status", ""),
            "persons_involved": r.get("persons_involved", []),
            "reported_by": reported_by_name,
            "incident_date": r.get("incident_date", ""),
            "investigation_notes": r.get("investigation_notes", ""),
            "corrective_actions": r.get("corrective_actions", []),
            "attachments": r.get("attachments", []),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_incidents_list, get_core_incident_detail]
