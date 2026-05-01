"""Zepth Core HSE Audits tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_hse_audits_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_hse_audits agent."""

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
    def get_core_hse_audits_list(
        project_id: str,
        status: Optional[str] = None,
        auditor_id: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 0,
        page_size: int = 20,
    ) -> dict:
        """List HSE audits for a project with optional filters.

        Args:
            project_id: The project ID
            status: Filter by status — 'scheduled' / 'completed' / 'overdue'
            auditor_id: Filter by auditor user ID
            date_from: Start date YYYY-MM-DD
            date_to: End date YYYY-MM-DD
            page: Page number (1-based). Default: 1
            page_size: Items per page. Default: 20.
        """
        pid = int(project_id)
        body: dict = {**_auth_body(), "project_id": pid, "page": page, "page_size": page_size}
        if status:
            body["status"] = status
        if auditor_id is not None:
            body["auditor_id"] = auditor_id
        if date_from:
            body["date_from"] = date_from
        if date_to:
            body["date_to"] = date_to

        raw = safe_request(
            "POST", f"{_base}/hse/audits/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core HSE audits",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list HSE audits"}

        # API returns: { "data": [...], "total": N, "page": N, "page_size": N }
        items = raw.get("data", []) if isinstance(raw, dict) else []
        total = raw.get("total", len(items) if isinstance(items, list) else 0)

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "audit_type": r.get("audit_type", ""),
                "auditor_name": r.get("auditor_name", ""),
                "status": r.get("status", ""),
                "audit_date": r.get("audit_date", ""),
                "overall_score": r.get("overall_score"),
                "corrective_action_required": r.get("corrective_action_required", False),
                "priority": r.get("priority", ""),
                "reference_number": r.get("reference_number", ""),
                "created_at": r.get("created_at", ""),
            })

        return {"total": total, "page": page, "page_size": page_size, "hse_audits": records}

    @tool
    def get_core_hse_audit_detail(audit_id: str) -> dict:
        """Get full details for a single HSE audit including findings and attachments.

        Args:
            audit_id: Numeric audit ID
        """
        rid = int(audit_id)
        raw = safe_request(
            "POST", f"{_base}/hse/audits/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core HSE audit details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch HSE audit"}

        # API returns: { "data": [...], ... }
        data = raw.get("data", []) if isinstance(raw, dict) else []
        r = data[0] if isinstance(data, list) and data else {}
        r = r if isinstance(r, dict) else {}

        user = r.get("users") or {}
        created_by_name = ""
        if isinstance(user, dict):
            created_by_name = f"{user.get('first_name', '')} {user.get('last_name', '')}".strip()

        return {
            "id": r.get("id"),
            "audit_type": r.get("audit_type", ""),
            "auditor_name": r.get("auditor_name", ""),
            "status": r.get("status", ""),
            "audit_date": r.get("audit_date", ""),
            "overall_score": r.get("overall_score"),
            "corrective_action_required": r.get("corrective_action_required", False),
            "audit_standard": r.get("audit_standard", ""),
            "audit_scope": r.get("audit_scope", ""),
            "regulation_reference": r.get("regulation_reference", ""),
            "drawing_reference": r.get("drawing_reference", ""),
            "cost_impact_amount": r.get("cost_impact_amount", 0),
            "time_impact_days": r.get("time_impact_days", 0),
            "priority": r.get("priority", ""),
            "reference_number": r.get("reference_number", ""),
            "revision": r.get("revision"),
            "preventive_action": r.get("preventive_action", ""),
            "created_by": created_by_name,
            "created_at": r.get("created_at", ""),
            "approved_at": r.get("approved_at"),
            "closed_at": r.get("closed_at"),
        }

    return [get_core_hse_audits_list, get_core_hse_audit_detail]
