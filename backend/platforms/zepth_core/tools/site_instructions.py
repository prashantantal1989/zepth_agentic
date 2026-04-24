"""Zepth Core Site Instructions tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_site_instructions_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_site_instructions agent."""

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
    def get_core_site_instructions_list(
        project_id: str,
        status: Optional[str] = None,
        issued_by: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """List site instructions for a project with optional filters.

        Args:
            project_id: The project ID
            status: Filter by status — 'open' / 'acknowledged' / 'closed'
            issued_by: Filter by issuer user ID
            date_from: Start date YYYY-MM-DD
            date_to: End date YYYY-MM-DD
            page: Page number (1-based). Default: 1
            page_size: Items per page. Default: 20.
        """
        pid = int(project_id)
        body: dict = {**_auth_body(), "project_id": pid, "page": page, "page_size": page_size}
        if status:
            body["status"] = status
        if issued_by is not None:
            body["issued_by"] = issued_by
        if date_from:
            body["date_from"] = date_from
        if date_to:
            body["date_to"] = date_to

        raw = safe_request(
            "POST", f"{_base}/site-instructions/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core site instructions",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list site instructions"}

        data_obj = _data(raw, {})
        items = data_obj.get("records", []) if isinstance(data_obj, dict) else []
        total = data_obj.get("total", 0) if isinstance(data_obj, dict) else 0

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "si_number": r.get("si_number", ""),
                "title": r.get("title", ""),
                "status": r.get("status", ""),
                "issued_by": r.get("issued_by", ""),
                "issued_date": r.get("issued_date", ""),
            })

        return {"total": total, "page": page, "page_size": page_size, "site_instructions": records}

    @tool
    def get_core_site_instruction_detail(instruction_id: str) -> dict:
        """Get full details for a single site instruction.

        Args:
            instruction_id: Numeric site instruction ID
        """
        rid = int(instruction_id)
        raw = safe_request(
            "POST", f"{_base}/site-instructions/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core site instruction details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch site instruction"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        issued_by = r.get("issued_by") or {}
        issued_by_name = issued_by.get("name", "") if isinstance(issued_by, dict) else str(issued_by)

        return {
            "id": r.get("id"),
            "si_number": r.get("si_number", ""),
            "title": r.get("title", ""),
            "description": r.get("description", ""),
            "status": r.get("status", ""),
            "issued_by": issued_by_name,
            "issued_date": r.get("issued_date", ""),
            "acknowledged_by": r.get("acknowledged_by"),
            "acknowledged_date": r.get("acknowledged_date"),
            "attachments": r.get("attachments", []),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_site_instructions_list, get_core_site_instruction_detail]
