"""LangChain tool definitions for the Transmittal Agent.

Factory function returns 5 @tool functions that query Zepth Transmittal APIs.
"""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.config import get_settings
from backend.tools.http_client import safe_request
from backend.tools.transmittal_middleware import (
    build_transmittal_list_request,
    transform_draft_list,
    transform_email_history,
    transform_transmittal_index,
    transform_transmittal_list,
    transform_transmittal_view,
)

logger = logging.getLogger(__name__)

# Module-level schema cache: {project_id: clean_schema_dict}
_schema_cache: dict[int, dict] = {}


def create_transmittal_tools(auth, base_url: str, **kwargs) -> list:
    """Create and return the 5 transmittal tools bound to *auth* and *base_url*."""

    def _full_doc_url(project_id: int, doc_url: str) -> str:
        if not doc_url:
            return ""
        cdn = get_settings().zepth_cdn_url.rstrip("/")
        return f"{cdn}/doc_mgmt/{project_id}/docs/{doc_url}"

    @tool
    def get_transmittal_index(project_id: str) -> dict:
        """Get the transmittal module schema and filter vocabulary for a project.

        Returns project context, companies, users (stripped of sensitive data),
        and purpose of issue categories. Call this first to understand available
        filters and resolve company/user names to IDs.

        Args:
            project_id: The Zepth project ID (e.g., '67')
        """
        pid = int(project_id)
        if pid in _schema_cache:
            return _schema_cache[pid]

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/transmittal/index",
            headers=headers,
            json={"project_id": pid, "user_id": auth.user_id},
            context="fetching transmittal schema",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        clean = transform_transmittal_index(raw)
        _schema_cache[pid] = clean
        return clean

    @tool
    def get_transmittal_list(
        project_id: str,
        tab_type: str = "all",
        search: Optional[str] = None,
        ref_filter: Optional[str] = None,
        subject_filter: Optional[str] = None,
        daterange: Optional[str] = None,
        from_company_filter: Optional[str] = None,
        to_company_filter: Optional[str] = None,
        purpose_of_issue_filter: Optional[str] = None,
        start: int = 0,
        length: int = 100,
    ) -> dict:
        """Get filtered list of transmittals with pagination.

        This is the primary query tool. Supports tab type, date range,
        company, user, purpose, and free text filters.

        For tab_type:
        - 'all': All published transmittals (default, use for KPIs/analytics)
        - 'pending': Transmittals awaiting action from current user
        - 'inbox': Transmittals received by current user
        - 'sent': Transmittals sent by current user

        For daterange, use format: 'January 5, 2026 - January 14, 2026'
        For purpose_of_issue_filter, use the purpose ID from get_transmittal_index.

        Args:
            project_id: The Zepth project ID
            tab_type: Tab filter — 'all', 'pending', 'inbox', or 'sent'
            search: Global search across all fields
            ref_filter: Filter by reference number
            subject_filter: Filter by subject text
            daterange: Date range filter (e.g., 'January 5, 2026 - January 14, 2026')
            from_company_filter: Filter by sender company name
            to_company_filter: Filter by recipient company name
            purpose_of_issue_filter: Filter by purpose of issue ID
            start: Pagination offset (0-based)
            length: Page size (default 100 for analytics, use 10 for display)
        """
        pid = int(project_id)
        token = auth.get_valid_token()

        body = build_transmittal_list_request(
            project_id=pid,
            user_id=auth.user_id,
            token=token,
            tab_type=tab_type,
            search=search,
            ref_filter=ref_filter,
            subject_filter=subject_filter,
            daterange=daterange,
            from_company_filter=from_company_filter,
            to_company_filter=to_company_filter,
            purpose_of_issue_filter=purpose_of_issue_filter,
            start=start,
            length=length,
        )

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/transmittal/getTransmittalByTab",
            headers=headers, json=body, context="fetching transmittal list",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_transmittal_list(raw)

    @tool
    def get_transmittal_detail(project_id: str, transmittal_id: str) -> dict:
        """Get full details for a single transmittal including attached documents
        grouped by discipline, acknowledgement history, and full message body.

        Use this for drill-down queries about a specific transmittal's documents,
        acknowledgements, or content. Documents include full Document Register
        metadata (document_no, title, revision, type, version, status).

        Args:
            project_id: The Zepth project ID (e.g., '67')
            transmittal_id: The numeric transmittal ID from get_transmittal_list
        """
        pid = int(project_id)
        tid = int(transmittal_id)

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/transmittal/view",
            headers=headers,
            json={
                "project_id": pid,
                "user_id": auth.user_id,
                "transmittal_id": tid,
            },
            context="fetching transmittal detail",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw

        if isinstance(raw, dict) and raw.get("status") != "success":
            return {"error": raw.get("message", "Transmittal not found")}

        result = transform_transmittal_view(raw)
        for disc_docs in result.get("documents", {}).get("by_discipline", {}).values():
            for d in disc_docs:
                d["file_url"] = _full_doc_url(pid, d.get("doc_url", ""))
        return result

    @tool
    def get_email_history(project_id: str, transmittal_id: str) -> dict:
        """Get the complete send event and recipient history for a transmittal.

        Shows every send event (initial + resends), recipients grouped by
        company-role, delivery status, and external/internal classification.
        Aggregates unique recipient count across all events.

        Args:
            project_id: The Zepth project ID (e.g., '67')
            transmittal_id: The numeric transmittal ID
        """
        pid = int(project_id)
        tid = int(transmittal_id)

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/transmittal/getSentEmailHistory",
            headers=headers,
            json={
                "project_id": pid,
                "transmittal_id": tid,
            },
            context="fetching email history",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_email_history(raw, transmittal_id=tid)

    @tool
    def get_draft_list(project_id: str) -> dict:
        """Get all draft (unpublished) transmittals for stale draft analysis.

        Drafts are transmittals created but never published. Many have null
        subject, purpose, and reference number (incomplete/abandoned).
        Use for pipeline visibility, draft health KPIs, and stale draft
        detection (drafts older than 14 days are considered stale).

        Args:
            project_id: The Zepth project ID
        """
        pid = int(project_id)

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/transmittal/transmittalDraftList",
            headers=headers,
            json={
                "project_id": pid,
                "user_id": auth.user_id,
            },
            context="fetching draft transmittals",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_draft_list(raw)

    return [get_transmittal_index, get_transmittal_list, get_transmittal_detail,
            get_email_history, get_draft_list]
