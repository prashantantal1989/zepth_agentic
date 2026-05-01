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
        page: int = 0,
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
            "GET", f"{_base}/site-instructions/list/{pid}",
            headers=auth.get_auth_headers(),
            context="listing core site instructions",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list site instructions"}

        # API returns: { "data": [...], "total": N }
        items = raw.get("data", []) if isinstance(raw, dict) else []
        total = raw.get("total", len(items) if isinstance(items, list) else 0)

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "reference_number": r.get("reference_number", ""),
                "subject": r.get("subject", ""),
                "description": r.get("description", ""),
                "status": r.get("status", ""),
                "instruction_date": r.get("instruction_date", ""),
                "is_mandatory": r.get("is_mandatory", False),
                "severity": r.get("severity", ""),
                "si_category": r.get("si_category", ""),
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
            "GET", f"{_base}/site-instructions/{rid}",
            headers=auth.get_auth_headers(),
            context="fetching core site instruction details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch site instruction"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        return {
            "id": r.get("id"),
            "reference_number": r.get("reference_number", ""),
            "subject": r.get("subject", ""),
            "description": r.get("description", ""),
            "status": r.get("status", ""),
            "instruction_date": r.get("instruction_date", ""),
            "is_mandatory": r.get("is_mandatory", False),
            "severity": r.get("severity", ""),
            "si_category": r.get("si_category", ""),
            "compliance_deadline": r.get("compliance_deadline"),
            "acknowledged_at": r.get("acknowledged_at"),
            "contract_clause": r.get("contract_clause", ""),
            "drawing_reference": r.get("drawing_reference", ""),
            "specification_section": r.get("specification_section", ""),
            "attachments": r.get("attachments", []),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_site_instructions_list, get_core_site_instruction_detail]
