"""LangChain tool definitions for the Mail (Correspondence) Agent.

Factory function returns 5 @tool functions that query Zepth Correspondence APIs.
"""

from __future__ import annotations

import logging

from langchain_core.tools import tool

from backend.tools.http_client import safe_request
from backend.tools.mail_middleware import (
    transform_docs_response,
    transform_index_response,
    transform_list_response,
    transform_thread_response,
    transform_view_response,
)

logger = logging.getLogger(__name__)

# Module-level schema cache: {project_id: clean_schema_dict}
_schema_cache: dict[int, dict] = {}


def create_mail_tools(auth, base_url: str, **kwargs) -> list:
    """Create and return the 5 mail tools bound to *auth* and *base_url*."""

    @tool
    def get_mail_schema(project_id: str) -> dict:
        """Get Mail module schema and project context.

        Call this first to initialize the agent's understanding of the project.
        Returns project metadata, correspondence types, company directory,
        and user directory (with sensitive fields stripped).

        Args:
            project_id: The Zepth project ID (e.g., '249')
        """
        pid = int(project_id)
        if pid in _schema_cache:
            return _schema_cache[pid]

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/correspondence/index",
            headers=headers,
            json={
                "project_id": pid,
                "user_id": auth.user_id,
            },
            context="fetching mail schema",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        clean = transform_index_response(raw)
        _schema_cache[pid] = clean
        return clean

    @tool
    def get_mail_list(
        project_id: str,
        cor_type: str = "all",
        start: int = 0,
        length: int = 50,
        ref_filter: str = "",
        subject_filter: str = "",
        daterange: str = "",
    ) -> dict:
        """List and filter correspondence items with pagination.

        Returns a paginated list of correspondence items matching filter criteria.
        Every Q&A query, KPI computation, and risk detection depends on this tool.

        Args:
            project_id: The Zepth project ID (e.g., '249')
            cor_type: Tab filter — 'all' returns everything (default).
            start: Pagination offset (0-based, default 0).
            length: Results per page (default 50, max ~100).
            ref_filter: Filter by correspondence reference number (e.g., 'UO-PBNTRC-CE-00004').
            subject_filter: Filter by subject text.
            daterange: Date range filter string.
        """
        pid = int(project_id)
        headers = auth.get_auth_headers()
        token = auth.get_valid_token()

        raw = safe_request(
            "POST", f"{base_url}/correspondence/getCorrespondenceByTab",
            headers=headers,
            json={
                "project_id": pid,
                "user_id": auth.user_id,
                "type": cor_type,
                "thread_view": 1,
                "start": start,
                "length": length,
                "draw": 1,
                "allFilter": "",
                "ref_filter": ref_filter,
                "subject_filter": subject_filter,
                "daterange": daterange,
                "token": token,
            },
            context="fetching mail list",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_list_response(raw)

    @tool
    def get_mail_detail(project_id: str, cor_id: str) -> dict:
        """Get full details for a single correspondence item.

        Returns complete metadata including subject, message body, status,
        response count, and lightweight thread records. Use this for
        answering questions about a specific correspondence.

        Args:
            project_id: The Zepth project ID (e.g., '249')
            cor_id: The correspondence ID (e.g., '431')
        """
        pid = int(project_id)
        cid = int(cor_id)

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/correspondence/view",
            headers=headers,
            json={
                "cor_id": cid,
                "project_id": pid,
                "user_id": auth.user_id,
                "node_id": 0,
            },
            context="fetching mail detail",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw

        if raw.get("status") not in ("success", None) and "data" not in raw:
            return {"error": raw.get("message", "Correspondence not found")}

        return transform_view_response(raw)

    @tool
    def get_mail_thread(project_id: str, thread_id: str) -> dict:
        """Get full thread with recipients and attached documents.

        This is the richest API — returns the complete thread chain including
        To/CC recipients, attached documents, and response counts. Use this
        for answering questions about correspondence threads, recipients,
        and attachments.

        Args:
            project_id: The Zepth project ID (e.g., '249')
            thread_id: The thread ID from a correspondence item (e.g., '418').
                       Use the thread_id field from get_mail_list or get_mail_detail.
        """
        pid = int(project_id)
        tid = int(thread_id)

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/correspondence/getAllCorrByThreadId",
            headers=headers,
            json={
                "thread_id": tid,
                "project_id": pid,
                "user_id": auth.user_id,
            },
            context="fetching mail thread",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_thread_response(raw)

    @tool
    def get_mail_docs(project_id: str, cor_id: str) -> dict:
        """Get Document Register metadata for documents attached to a correspondence.

        Returns full document details including document number, title, version,
        revision, review status, discipline, and company. This bridges the Mail
        module with the Document Register.

        Args:
            project_id: The Zepth project ID (e.g., '249')
            cor_id: The correspondence ID (e.g., '431')
        """
        pid = int(project_id)
        cid = int(cor_id)

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/correspondence/getCorDocs",
            headers=headers,
            json={
                "cor_id": cid,
                "project_id": pid,
                "user_id": auth.user_id,
            },
            context="fetching mail documents",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_docs_response(raw)

    @tool
    def create_draft_mail_template(project_id: str) -> dict:
        """Generate a contextual draft mail template for the user to review.

        Call this when the user asks to create, draft, or compose a new mail/correspondence.
        Fetches project schema to get correspondence types, then returns a pre-filled
        draft structure. The agent MUST embed the returned dict as a ```draft JSON block
        in the response text so the frontend can extract and display it.

        Args:
            project_id: The Zepth project ID (e.g., '249')
        """
        pid = int(project_id)
        headers = auth.get_auth_headers()

        if pid in _schema_cache:
            schema = _schema_cache[pid]
        else:
            raw = safe_request(
                "POST", f"{base_url}/correspondence/index",
                headers=headers,
                json={"project_id": pid, "user_id": auth.user_id},
                context="fetching schema for draft template",
            )
            if isinstance(raw, dict) and "error" in raw:
                return raw
            schema = transform_index_response(raw)
            _schema_cache[pid] = schema

        project_name = schema.get("project", {}).get("name", "Project")
        corr_types = schema.get("correspondence_types", [])

        default_type = {"id": "", "name": "Email"}
        for t in corr_types:
            if t.get("name", "").lower() == "email":
                default_type = t
                break
        if not default_type.get("id") and corr_types:
            default_type = corr_types[0]

        return {
            "type_label": default_type.get("name", "Email"),
            "type_id": str(default_type.get("id", "")),
            "subject": f"RE: [{project_name}] - [Subject]",
            "message": (
                "<p>Dear Team,</p>"
                "<p>Please find below correspondence regarding the above-referenced project.</p>"
                "<p>[Add your message here]</p>"
                "<p>Best regards,</p>"
            ),
            "to_suggestion": "Project Manager",
            "cc_suggestion": "Site Engineer",
        }

    return [get_mail_schema, get_mail_list, get_mail_detail, get_mail_thread, get_mail_docs, create_draft_mail_template]
