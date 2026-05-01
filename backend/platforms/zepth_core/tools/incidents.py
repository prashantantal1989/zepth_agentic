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
        page: int = 0,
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
            "GET", f"{_base}/incidents/list/{pid}",
            headers=auth.get_auth_headers(),
            context="listing core incidents",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list incidents"}

        # API returns: { "data": [...], "total": N }
        items = raw.get("data", []) if isinstance(raw, dict) else []
        total = raw.get("total", len(items) if isinstance(items, list) else 0)

        records = []
        for r in (items if isinstance(items, list) else []):
            incident_type = r.get("incident_type", "")
            description = r.get("description", "")
            title = (
                incident_type.replace("_", " ").title() if incident_type
                else (description[:60] + "..." if len(description) > 60 else description)
            )
            ref = r.get("reference_number", "") or f"INC-{r.get('id', '')}"
            records.append({
                "internal_id": r.get("id"),
                "reference_number": ref,
                "title": title,
                "incident_type": incident_type,
                "description": description,
                "severity": r.get("severity", ""),
                "status": r.get("status", ""),
                "incident_date": r.get("incident_date", ""),
                "location": r.get("location", ""),
                "priority": r.get("priority", ""),
                "injured_person_name": r.get("injured_person_name", ""),
                "days_lost": r.get("days_lost", 0),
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
            "GET", f"{_base}/incidents/{rid}",
            headers=auth.get_auth_headers(),
            context="fetching core incident details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch incident"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        return {
            "id": r.get("id"),
            "reference_number": r.get("reference_number", ""),
            "incident_type": r.get("incident_type", ""),
            "description": r.get("description", ""),
            "severity": r.get("severity", ""),
            "status": r.get("status", ""),
            "incident_date": r.get("incident_date", ""),
            "incident_time": r.get("incident_time"),
            "location": r.get("location", ""),
            "priority": r.get("priority", ""),
            "immediate_action": r.get("immediate_action", ""),
            "root_cause": r.get("root_cause", ""),
            "corrective_action": r.get("corrective_action", ""),
            "preventive_action": r.get("preventive_action", ""),
            "injured_person_name": r.get("injured_person_name", ""),
            "injured_person_type": r.get("injured_person_type", ""),
            "body_part_affected": r.get("body_part_affected", ""),
            "days_lost": r.get("days_lost", 0),
            "equipment_involved": r.get("equipment_involved", ""),
            "work_activity": r.get("work_activity", ""),
            "investigation_status": r.get("investigation_status", ""),
            "investigation_date": r.get("investigation_date"),
            "investigation_team": r.get("investigation_team", ""),
            "rca_category_structured": r.get("rca_category_structured", ""),
            "regulatory_notified": r.get("regulatory_notified", False),
            "regulatory_reference": r.get("regulatory_reference", ""),
            "ca_status": r.get("ca_status", ""),
            "cost_impact_amount": r.get("cost_impact_amount", 0),
            "distribution_list": r.get("distribution_list", []),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_incidents_list, get_core_incident_detail]
