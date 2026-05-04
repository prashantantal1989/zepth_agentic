"""Zepth Core RFI tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.config import get_settings
from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_rfi_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_rfi agent."""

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

    def _user_name(u) -> str:
        if isinstance(u, dict):
            return f"{u.get('first_name', '')} {u.get('last_name', '')}".strip()
        return ""

    # ── Tool 1 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_rfi_list(
        project_id: str,
        discipline_id: Optional[int] = None,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        page: int = 0,
        page_size: int = 20,
    ) -> dict:
        """List RFIs for a project with optional filters.

        Use for listing, searching, status summaries, and overdue detection.

        Args:
            project_id: The Zepth Core project ID (e.g., '2')
            discipline_id: Filter by discipline ID
            status: Filter by status — 'submitted' / 'answered' / 'closed'
            priority: Filter by priority — 'high' / 'medium' / 'low'
            page: Page number (0-based). Default: 0
            page_size: Items per page. Default: 20. Use 100 for analytics.
        """
        pid = int(project_id)
        body: dict = {
            **_auth_body(),
            "project_id": pid,
            "page": page,
            "page_size": page_size,
        }
        if discipline_id is not None:
            body["discipline_id"] = discipline_id
        if status:
            body["status"] = status
        if priority:
            body["priority"] = priority

        raw = safe_request(
            "POST", f"{_base}/rfis/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core RFIs",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list RFIs"}

        items = _data(raw, [])
        total = _pagination_total(raw)

        rfis = []
        for r in (items if isinstance(items, list) else []):
            rfis.append({
                "id": r.get("id"),
                "reference_no": r.get("reference_id", "") or r.get("reference_no", ""),
                "title": r.get("title", ""),
                "status": r.get("status", ""),
                "priority": r.get("priority", ""),
                "due_date": r.get("due_date", ""),
                "created_at": r.get("created_at", ""),
                "discipline_id": r.get("discipline_id"),
                "responsible_company": (r.get("companies") or {}).get("name", ""),
                "rfi_manager": _user_name(r.get("rfi_manager")),
                "review_response_count": len(r.get("rfi_review_responses") or []),
            })

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "rfis": rfis,
        }

    # ── Tool 2 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_rfi_detail(rfi_id: str) -> dict:
        """Get full details for a single RFI including question, answer, attachments, and comments.

        Args:
            rfi_id: Numeric RFI ID (e.g., '30')
        """
        rid = int(rfi_id)
        raw = safe_request(
            "POST", f"{_base}/rfis/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core RFI details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch RFI"}

        payload = _data(raw, raw)
        if isinstance(payload, list) and payload:
            payload = payload[0]
        r = payload if isinstance(payload, dict) else {}

        distribution = []
        for d in (r.get("distribution_list_resolved") or []):
            distribution.append({
                "name": d.get("name", ""),
                "email": d.get("email", ""),
                "company": d.get("company", ""),
            })

        attachments = []
        for a in (r.get("rfi_attachments") or []):
            attachments.append({
                "file_name": a.get("file_name", ""),
                "file_url": a.get("file_url", ""),
            })

        comments = []
        for c in (r.get("rfi_comments") or []):
            comments.append({
                "comment": c.get("comment", ""),
                "created_by": c.get("created_by"),
                "created_at": c.get("created_at", ""),
            })

        review_responses = []
        for rev in (r.get("rfi_review_responses") or []):
            review_responses.append({
                "reviewer_id": rev.get("reviewer_id"),
                "reviewer_name": rev.get("reviewer_name", ""),
                "role": rev.get("role", ""),
                "response_date": rev.get("response_date", ""),
            })

        return {
            "id": r.get("id"),
            "reference_no": r.get("reference_id", "") or r.get("reference_no", ""),
            "title": r.get("title", ""),
            "question": r.get("question", ""),
            "answer": r.get("answer", ""),
            "status": r.get("status", ""),
            "priority": r.get("priority", ""),
            "due_date": r.get("due_date", ""),
            "created_at": r.get("created_at", ""),
            "discipline_id": r.get("discipline_id"),
            "responsible_company": (r.get("companies") or {}).get("name", ""),
            "rfi_manager": _user_name(r.get("rfi_manager")),
            "official_responder": _user_name(r.get("official_responder")),
            "created_by": _user_name(r.get("creator")),
            "location": (r.get("locations") or {}).get("name", ""),
            "distribution_list": distribution,
            "attachments": attachments,
            "comments": comments,
            "review_responses": review_responses,
        }

    return [
        get_core_rfi_list,
        get_core_rfi_detail,
    ]
