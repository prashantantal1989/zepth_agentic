"""Zepth Core Mail (Correspondence) tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.config import get_settings
from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_mail_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_mail_intelligence agent."""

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
    def get_core_mail_list(
        project_id: str,
        folder: Optional[str] = None,
        search: Optional[str] = None,
        mail_type_id: Optional[int] = None,
        from_user_id: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 0,
        page_size: int = 20,
    ) -> dict:
        """List correspondence (mail) for a project with optional filters.

        Use for listing, searching, filtering, and KPI queries about mail/correspondence.

        Args:
            project_id: The Zepth Core project ID (e.g., '2')
            folder: 'inbox' / 'sent' / 'starred' / 'all'. Omit for all.
            search: Keyword search across subject and body
            mail_type_id: Filter by mail type ID (e.g. Correspondence, Notice, etc.)
            from_user_id: Filter by sender numeric user ID only — NEVER pass a name or guessed value here. To filter by person name, omit this and match the `sent_by` field in results.
            date_from: Start date filter — YYYY-MM-DD
            date_to: End date filter — YYYY-MM-DD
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
        if folder:
            body["folder"] = folder
        if search:
            body["search"] = search
        if mail_type_id is not None:
            body["mail_type_id"] = mail_type_id
        if from_user_id is not None:
            body["from_user_id"] = from_user_id
        if date_from:
            body["date_from"] = date_from
        if date_to:
            body["date_to"] = date_to

        raw = safe_request(
            "POST", f"{_base}/mail/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core mail",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list mail"}

        items = _data(raw, [])
        total = _pagination_total(raw)

        mails = []
        for m in (items if isinstance(items, list) else []):
            mails.append({
                "id": m.get("id"),
                "reference_number": m.get("reference_number", ""),
                "subject": m.get("subject", ""),
                "status": m.get("status", ""),
                "due_status": m.get("due_status", ""),
                "due_date": m.get("due_date", ""),
                "sent_at": m.get("sent_at", ""),
                "created_at": m.get("created_at", ""),
                "is_private": m.get("is_private", False),
                "thread_id": m.get("thread_id"),
                "parent_mail_id": m.get("parent_mail_id"),
                "reply_count": m.get("reply_count", 0),
                "unread_count": m.get("unread_count", 0),
                "mail_type": (m.get("doc_mail_types") or {}).get("name", ""),
                "sent_by": _user_name(m.get("users")),
            })

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "mail": mails,
        }

    # ── Tool 2 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_mail_detail(mail_id: str) -> dict:
        """Get full thread details for a correspondence item including all replies and attachments.

        Returns the entire thread (original + all replies). Each thread item has
        recipients and attached documents.

        Args:
            mail_id: Numeric mail/thread ID (e.g., '55')
        """
        mid = int(mail_id)
        raw = safe_request(
            "POST", f"{_base}/mail/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": mid},
            context="fetching core mail details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch mail"}

        items = _data(raw, [])
        if not isinstance(items, list):
            items = [items] if isinstance(items, dict) else []

        thread = []
        for m in items:
            if not isinstance(m, dict):
                continue

            recipients = []
            for r in (m.get("mail_recipients") or []):
                recipients.append({
                    "type": r.get("recipient_type", ""),
                    "name": _user_name(r.get("users")),
                    "email": (r.get("users") or {}).get("email", ""),
                    "is_read": r.get("is_read", False),
                })

            attachments = []
            for a in (m.get("mail_attachments") or []):
                doc = a.get("documents") or {}
                attachments.append({
                    "attachment_type": a.get("attachment_type", ""),
                    "document_id": a.get("document_id"),
                    "document_no": doc.get("document_no", ""),
                    "title": doc.get("title", ""),
                    "revision": doc.get("revision", ""),
                    "version": doc.get("version"),
                    "file_type": doc.get("file_type", ""),
                })

            thread.append({
                "id": m.get("id"),
                "reference_number": m.get("reference_number", ""),
                "subject": m.get("subject", ""),
                "body": m.get("body", ""),
                "status": m.get("status", ""),
                "sent_at": m.get("sent_at", ""),
                "is_private": m.get("is_private", False),
                "is_starred": m.get("is_starred", False),
                "parent_mail_id": m.get("parent_mail_id"),
                "mail_type": (m.get("doc_mail_types") or {}).get("name", ""),
                "sent_by": _user_name(m.get("users")),
                "recipients": recipients,
                "attachments": attachments,
            })

        return {
            "mail_id": mid,
            "thread_count": len(thread),
            "thread": thread,
        }

    return [
        get_core_mail_list,
        get_core_mail_detail,
    ]
