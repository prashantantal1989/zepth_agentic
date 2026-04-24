"""Zepth Core Authority Approval tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.config import get_settings
from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_approval_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_authority_approval agent."""

    _base = get_settings().core_api_base_url.rstrip("/")

    def _auth_body() -> dict:
        return {"token": auth.get_valid_token(), "user_id": str(auth.user_id)}

    def _is_error(raw) -> bool:
        if not isinstance(raw, dict):
            return False
        return "error" in raw or raw.get("status") == "error"

    def _data(raw, default):
        if isinstance(raw, dict) and "data" in raw:
            return raw["data"]
        return default

    def _pagination_total(raw) -> int:
        if isinstance(raw, dict):
            pg = raw.get("pagination")
            if isinstance(pg, dict):
                return pg.get("total", 0)
            return raw.get("total", 0)
        return 0

    # ── Tool 1 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_approval_list(
        project_id: str,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        category: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 0,
        page_size: int = 20,
    ) -> dict:
        """List authority approval items for a project with optional filters.

        Use for listing regulatory approvals, permits, NOCs, and third-party sign-offs.

        Args:
            project_id: The Zepth Core project ID (e.g., '2')
            status: Filter by status — 'pending' / 'submitted' / 'approved' / 'rejected'
            priority: Filter by priority — 'high' / 'medium' / 'low'
            category: Filter by approval category (e.g. 'permits', 'safety')
            search: Keyword search across authority name and approval type
            page: Page number (0-based). Default: 0
            page_size: Items per page. Default: 20
        """
        pid = int(project_id)
        body: dict = {
            **_auth_body(),
            "project_id": pid,
            "page": page,
            "page_size": page_size,
        }
        if status:
            body["status"] = status
        if priority:
            body["priority"] = priority
        if category:
            body["category"] = category
        if search:
            body["search"] = search

        raw = safe_request(
            "POST", f"{_base}/approvals/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core authority approvals",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list authority approvals"}

        items = _data(raw, [])
        total = _pagination_total(raw)

        approvals = []
        for a in (items if isinstance(items, list) else []):
            approvals.append({
                "id": a.get("id"),
                "reference_number": a.get("reference_number", ""),
                "authority_name": a.get("authority_name", ""),
                "approval_type": a.get("approval_type", ""),
                "category": a.get("category", ""),
                "status": a.get("status", ""),
                "priority": a.get("priority", ""),
                "submission_date": a.get("submission_date", ""),
                "expected_date": a.get("expected_date", ""),
                "approval_date": a.get("approval_date"),
                "expiry_date": a.get("expiry_date"),
                "remarks": a.get("remarks", ""),
                "created_at": a.get("created_at", ""),
            })

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "approvals": approvals,
        }

    # ── Tool 2 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_approval_detail(approval_id: str) -> dict:
        """Get full details for a single authority approval item.

        Args:
            approval_id: Numeric approval ID (e.g., '5')
        """
        aid = int(approval_id)
        raw = safe_request(
            "POST", f"{_base}/approvals/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": aid},
            context="fetching core authority approval details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch authority approval"}

        payload = _data(raw, raw)
        if isinstance(payload, list) and payload:
            payload = payload[0]
        a = payload if isinstance(payload, dict) else {}

        return {
            "id": a.get("id"),
            "reference_number": a.get("reference_number", ""),
            "authority_name": a.get("authority_name", ""),
            "approval_type": a.get("approval_type", ""),
            "category": a.get("category", ""),
            "status": a.get("status", ""),
            "priority": a.get("priority", ""),
            "submission_date": a.get("submission_date", ""),
            "expected_date": a.get("expected_date", ""),
            "approval_date": a.get("approval_date"),
            "expiry_date": a.get("expiry_date"),
            "remarks": a.get("remarks", ""),
            "created_by": a.get("created_by"),
            "created_at": a.get("created_at", ""),
            "updated_at": a.get("updated_at", ""),
        }

    return [
        get_core_approval_list,
        get_core_approval_detail,
    ]
