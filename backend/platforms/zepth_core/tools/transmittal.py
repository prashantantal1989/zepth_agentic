"""Zepth Core Transmittal tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.config import get_settings
from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_transmittal_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_transmittal agent."""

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
            fn = u.get("first_name", "")
            ln = u.get("last_name", "")
            return f"{fn} {ln}".strip()
        return ""

    # ── Tool 1 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_transmittal_list(
        project_id: str,
        tab: Optional[str] = None,
        search: Optional[str] = None,
        subject: Optional[str] = None,
        purpose_id: Optional[int] = None,
        document_no: Optional[str] = None,
        from_user_id: Optional[int] = None,
        to_user_id: Optional[int] = None,
        page: int = 0,
        page_size: int = 20,
    ) -> dict:
        """List transmittals for a project with optional filters.

        Use for listing, searching, KPI computation, and analytics queries.

        Args:
            project_id: The Zepth Core project ID (e.g., '2')
            tab: Filter by status — 'drafts' (unsent) / 'sent' / 'inbox' (received). Omit for all.
            search: Keyword search across reference numbers and subjects
            subject: Filter by subject text
            purpose_id: Filter by transmittal purpose ID
            document_no: Filter by attached document number
            from_user_id: Filter by sender user ID
            to_user_id: Filter by recipient user ID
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
        if tab:
            body["tab"] = tab
        if search:
            body["search"] = search
        if subject:
            body["subject"] = subject
        if purpose_id is not None:
            body["purpose_id"] = purpose_id
        if document_no:
            body["document_no"] = document_no
        if from_user_id is not None:
            body["from_user_id"] = from_user_id
        if to_user_id is not None:
            body["to_user_id"] = to_user_id

        raw = safe_request(
            "POST", f"{_base}/transmittals/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core transmittals",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list transmittals"}

        items = _data(raw, [])
        total = _pagination_total(raw)

        transmittals = []
        for t in (items if isinstance(items, list) else []):
            transmittals.append({
                "id": t.get("id"),
                "reference_no": t.get("reference_no", ""),
                "subject": t.get("subject", ""),
                "status": t.get("status", ""),
                "purpose": (t.get("doc_transmittal_purposes") or {}).get("name", ""),
                "sent_at": t.get("sent_at", ""),
                "created_at": t.get("created_at", ""),
                "sent_by": _user_name(t.get("users")),
                "document_count": len(t.get("transmittal_documents") or []),
                "recipient_count": len(t.get("transmittal_recipients") or []),
            })

        result = {
            "type": "transmittal_list_artifact",
            "total": total,
            "page": page,
            "page_size": page_size,
            "transmittals": transmittals,
        }
        return result

    # ── Tool 2 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_transmittal_detail(transmittal_id: str) -> dict:
        """Get full details for a single transmittal including documents and recipients.

        Use for drill-down queries about a specific transmittal.

        Args:
            transmittal_id: Numeric transmittal ID (e.g., '10')
        """
        tid = int(transmittal_id)
        raw = safe_request(
            "POST", f"{_base}/transmittals/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": tid},
            context="fetching core transmittal details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch transmittal"}

        payload = _data(raw, raw)
        if isinstance(payload, list) and payload:
            payload = payload[0]
        t = payload if isinstance(payload, dict) else {}

        recipients = []
        for r in (t.get("transmittal_recipients") or []):
            recipients.append({
                "type": r.get("recipient_type", ""),
                "name": _user_name(r.get("users")),
                "email": (r.get("users") or {}).get("email", ""),
                "company": (r.get("users") or {}).get("client", ""),
            })

        documents = []
        for d in (t.get("transmittal_documents") or []):
            documents.append({
                "document_id": d.get("document_id"),
                "document_no": d.get("document_no", ""),
                "title": d.get("title", ""),
                "revision": d.get("revision", ""),
                "version": d.get("version"),
                "file_name": d.get("file_name", ""),
                "file_type": d.get("file_type", ""),
                "discipline": d.get("discipline_name", ""),
            })

        distributions = []
        for dist in (t.get("transmittal_distributions") or []):
            distributions.append({
                "sent_by": _user_name(dist.get("users")),
                "recipient_names": dist.get("recipient_names", ""),
                "sent_at": dist.get("sent_at", ""),
            })

        activity = []
        for a in (t.get("transmittal_activity_log") or []):
            activity.append({
                "action": a.get("action", ""),
                "details": a.get("details", ""),
                "performed_by": _user_name(a.get("users")),
                "created_at": a.get("created_at", ""),
            })

        return {
            "id": t.get("id"),
            "reference_no": t.get("reference_no", ""),
            "subject": t.get("subject", ""),
            "message": t.get("message", ""),
            "status": t.get("status", ""),
            "purpose": (t.get("doc_transmittal_purposes") or {}).get("name", ""),
            "sent_by": _user_name(t.get("users")),
            "sent_at": t.get("sent_at", ""),
            "created_at": t.get("created_at", ""),
            "recipients": recipients,
            "documents": documents,
            "distributions": distributions,
            "activity_log": activity,
        }

    return [
        get_core_transmittal_list,
        get_core_transmittal_detail,
    ]
