"""LangChain tool definitions for the Transmittal Agent.

Factory function returns 5 @tool functions that query Zepth Transmittal APIs.
"""

from __future__ import annotations

import logging
from typing import Optional

import httpx
from langchain_core.tools import tool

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

# Shared httpx timeout for slow Zepth APIs
_TIMEOUT = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0)


def create_transmittal_tools(auth, base_url: str, **kwargs) -> list:
    """Create and return the 5 transmittal tools bound to *auth* and *base_url*."""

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
        resp = httpx.post(
            f"{base_url}/transmittal/index",
            headers=headers,
            json={"project_id": pid, "user_id": auth.user_id},
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        clean = transform_transmittal_index(resp.json())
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
        resp = httpx.post(
            f"{base_url}/transmittal/getTransmittalByTab",
            headers=headers,
            json=body,
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        return transform_transmittal_list(resp.json())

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
        resp = httpx.post(
            f"{base_url}/transmittal/view",
            headers=headers,
            json={
                "project_id": pid,
                "user_id": auth.user_id,
                "transmittal_id": tid,
            },
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        payload = resp.json()

        if isinstance(payload, dict) and payload.get("status") != "success":
            return {"error": payload.get("message", "Transmittal not found")}

        return transform_transmittal_view(payload)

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
        resp = httpx.post(
            f"{base_url}/transmittal/getSentEmailHistory",
            headers=headers,
            json={
                "project_id": pid,
                "transmittal_id": tid,
            },
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        return transform_email_history(resp.json(), transmittal_id=tid)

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
        resp = httpx.post(
            f"{base_url}/transmittal/transmittalDraftList",
            headers=headers,
            json={
                "project_id": pid,
                "user_id": auth.user_id,
            },
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        return transform_draft_list(resp.json())

    return [get_transmittal_index, get_transmittal_list, get_transmittal_detail,
            get_email_history, get_draft_list]
