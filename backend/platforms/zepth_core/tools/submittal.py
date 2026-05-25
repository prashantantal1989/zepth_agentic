"""Zepth Core Submittal tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.config import get_settings
from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_submittal_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_submittal agent."""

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
    def get_core_submittal_list(
        project_id: str,
        discipline_id: Optional[int] = None,
        status: Optional[str] = None,
        page: int = 0,
        page_size: int = 20,
    ) -> dict:
        """List submittals for a project with optional filters.

        Use for listing, searching, status summaries, and overdue detection.

        Args:
            project_id: The Zepth Core project ID (e.g., '2')
            discipline_id: Filter by discipline ID
            status: Filter by exact DB status — 'draft' / 'submitted' / 'in_review' / 'under_review' / 'review_complete' / 'revision_required' / 'closed' / 'approved' / 'official_response_issued'. For UI groups like "open" or "closed", pass NO status filter and count/filter client-side.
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

        raw = safe_request(
            "POST", f"{_base}/submissions/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core submittals",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list submittals"}

        items = _data(raw, [])
        total = _pagination_total(raw)

        submittals = []
        for s in (items if isinstance(items, list) else []):
            submittals.append({
                "id": s.get("id"),
                "reference_id": s.get("reference_id", ""),
                "title": s.get("title", ""),
                "specification_section": s.get("specification_section", ""),
                "submission_type": s.get("submission_type", ""),
                "discipline_id": s.get("discipline_id"),
                "status": s.get("status", ""),
                "priority": s.get("priority", ""),
                "due_date": s.get("due_date", ""),
                "submission_date": s.get("submission_date", ""),
                "created_at": s.get("created_at", ""),
                "responsible_company": (s.get("companies") or {}).get("name", ""),
            })

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "submittals": submittals,
        }

    # ── Tool 2 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_submittal_detail(submittal_id: str) -> dict:
        """Get full details for a single submittal including review responses, comments, and documents.

        Args:
            submittal_id: Numeric submittal ID (e.g., '20')
        """
        sid = int(submittal_id)
        raw = safe_request(
            "POST", f"{_base}/submissions/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": sid},
            context="fetching core submittal details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch submittal"}

        payload = _data(raw, raw)
        if isinstance(payload, list) and payload:
            payload = payload[0]
        s = payload if isinstance(payload, dict) else {}

        linked_docs = []
        for d in (s.get("linked_documents") or []):
            linked_docs.append({
                "document_id": d.get("id"),
                "document_no": d.get("document_no", ""),
                "title": d.get("title", ""),
                "revision": d.get("revision", ""),
                "version": d.get("version"),
                "file_type": d.get("file_type", ""),
            })

        submission_docs = []
        for d in (s.get("submission_documents") or []):
            submission_docs.append({
                "file_name": d.get("file_name", ""),
                "file_url": d.get("file_url", ""),
                "file_size": d.get("file_size"),
            })

        comments = []
        for c in (s.get("submission_comments") or []):
            comments.append({
                "comment": c.get("comment", ""),
                "created_by": c.get("created_by"),
                "created_at": c.get("created_at", ""),
            })

        review_responses = []
        for r in (s.get("submittal_review_responses") or []):
            review_responses.append({
                "reviewer_id": r.get("reviewer_id"),
                "response": r.get("response", ""),
                "comment": r.get("comment", ""),
                "reviewed_at": r.get("reviewed_at", ""),
            })

        revisions = []
        for rev in (s.get("submittal_revisions") or []):
            revisions.append({
                "revision_no": rev.get("revision_no"),
                "reason": rev.get("reason", ""),
                "created_at": rev.get("created_at", ""),
            })

        return {
            "id": s.get("id"),
            "reference_id": s.get("reference_id", ""),
            "title": s.get("title", ""),
            "spec_section": s.get("spec_section", ""),
            "discipline_id": s.get("discipline_id"),
            "status": s.get("status", ""),
            "due_date": s.get("due_date", ""),
            "submitted_at": s.get("submitted_at", ""),
            "created_at": s.get("created_at", ""),
            "responsible_company": (s.get("companies") or {}).get("name", ""),
            "linked_documents": linked_docs,
            "submission_documents": submission_docs,
            "comments": comments,
            "review_responses": review_responses,
            "revisions": revisions,
        }

    return [
        get_core_submittal_list,
        get_core_submittal_detail,
    ]
