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
        page: int = 1,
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
            "POST", f"{_base}/hse-audits/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core HSE audits",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list HSE audits"}

        data_obj = _data(raw, {})
        items = data_obj.get("records", []) if isinstance(data_obj, dict) else []
        total = data_obj.get("total", 0) if isinstance(data_obj, dict) else 0

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "title": r.get("title", ""),
                "auditor": r.get("auditor", ""),
                "status": r.get("status", ""),
                "audit_date": r.get("audit_date", ""),
                "score": r.get("score"),
                "findings_count": r.get("findings_count", 0),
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
            "POST", f"{_base}/hse-audits/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core HSE audit details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch HSE audit"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        auditor = r.get("auditor") or {}
        auditor_name = auditor.get("name", "") if isinstance(auditor, dict) else str(auditor)

        return {
            "id": r.get("id"),
            "title": r.get("title", ""),
            "auditor": auditor_name,
            "status": r.get("status", ""),
            "audit_date": r.get("audit_date", ""),
            "score": r.get("score"),
            "findings": r.get("findings", []),
            "attachments": r.get("attachments", []),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_hse_audits_list, get_core_hse_audit_detail]
