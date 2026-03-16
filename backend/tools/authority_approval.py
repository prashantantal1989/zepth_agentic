"""LangChain tool definitions for the Authority Approval Agent.

Factory function returns 2 @tool functions that query Zepth Authority Approval APIs.
"""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request
from backend.tools.authority_approval_middleware import (
    transform_authority_approvals_response,
    transform_authority_index_response,
)

logger = logging.getLogger(__name__)

# Module-level schema cache: {project_id: clean_schema_dict}
_schema_cache: dict[int, dict] = {}


def create_authority_approval_tools(auth, base_url: str, **kwargs) -> list:
    """Create and return the 2 authority approval tools bound to *auth* and *base_url*."""

    @tool
    def get_authority_schema(project_id: str) -> dict:
        """Get the authority approval module context for a project.

        Returns project metadata, user role/permissions, and module
        configuration. Call this first to understand the user's access
        level and project context.

        Args:
            project_id: The Zepth project ID (e.g., '67')
        """
        pid = int(project_id)
        if pid in _schema_cache:
            return _schema_cache[pid]

        headers = auth.get_auth_headers()
        token = auth.get_valid_token()
        raw = safe_request(
            "POST", f"{base_url}/authority-approval-tracker/index",
            headers=headers,
            json={"project_id": pid, "user_id": auth.user_id, "token": token},
            context="fetching authority approval schema",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        clean = transform_authority_index_response(raw)
        _schema_cache[pid] = clean
        return clean

    @tool
    def get_authority_approvals(
        project_id: str,
        status: Optional[str] = None,
        tracker_name: Optional[str] = None,
        created_by: Optional[str] = None,
    ) -> dict:
        """Get all authority approval trackers for a project.

        Returns a list of all approval tracker categories with their
        publish status, version info, and creation metadata.

        Use filters to narrow results:
        - status: 'published' or 'draft'
        - tracker_name: Exact or partial tracker name (e.g., 'Design', 'Structural')
        - created_by: Name of the person who created the tracker

        Args:
            project_id: The Zepth project ID
            status: Filter by publish status ('published' or 'draft')
            tracker_name: Filter by tracker name
            created_by: Filter by creator name
        """
        pid = int(project_id)

        headers = auth.get_auth_headers()
        token = auth.get_valid_token()
        raw = safe_request(
            "POST", f"{base_url}/authority-approval-tracker/getAuthorityApprovals",
            headers=headers,
            json={"project_id": pid, "user_id": auth.user_id, "token": token},
            context="fetching authority approvals",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        result = transform_authority_approvals_response(raw)

        # Client-side filtering
        trackers = result["trackers"]

        if status:
            status_lower = status.lower()
            trackers = [t for t in trackers if t["status"].lower() == status_lower]

        if tracker_name:
            name_lower = tracker_name.lower()
            trackers = [
                t for t in trackers
                if name_lower in t["name"].lower()
            ]

        if created_by:
            creator_lower = created_by.lower()
            trackers = [
                t for t in trackers
                if creator_lower in (t.get("created_by") or "").lower()
            ]

        # Recompute counts after filtering
        published = sum(1 for t in trackers if t["status"] == "published")
        draft = sum(1 for t in trackers if t["status"] == "draft")

        return {
            "total_trackers": len(trackers),
            "published_count": published,
            "draft_count": draft,
            "trackers": trackers,
        }

    return [get_authority_schema, get_authority_approvals]
