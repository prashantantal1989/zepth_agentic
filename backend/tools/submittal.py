"""LangChain tool definitions for the Submittal Agent.

Factory function returns 4 @tool functions that query Zepth Submittal APIs.
"""

from __future__ import annotations

import logging
from typing import Optional

import httpx
from langchain_core.tools import tool

from backend.tools.submittal_middleware import (
    build_submittal_filter_request,
    transform_ball_in_court_response,
    transform_submittal_detail_response,
    transform_submittal_filter_response,
    transform_submittal_index_response,
)

logger = logging.getLogger(__name__)

# Module-level schema cache: {project_id: clean_schema_dict}
_schema_cache: dict[int, dict] = {}

# Shared httpx timeout for slow Zepth APIs
_TIMEOUT = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0)


def create_submittal_tools(auth, base_url: str) -> list:
    """Create and return the 4 submittal tools bound to *auth* and *base_url*."""

    @tool
    def get_submittal_schema(project_id: str) -> dict:
        """Get the submittal register schema and filter options for a project.

        Returns valid filter values (submittal types, statuses, responsible companies).
        Call this first to understand what filters are available.

        Args:
            project_id: The Zepth project ID (e.g., '249')
        """
        pid = int(project_id)
        if pid in _schema_cache:
            return _schema_cache[pid]

        headers = auth.get_auth_headers()
        token = auth.get_valid_token()
        resp = httpx.post(
            f"{base_url}/submittal/index",
            headers=headers,
            json={"project_id": pid, "user_id": auth.user_id, "token": token},
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        clean = transform_submittal_index_response(resp.json())
        _schema_cache[pid] = clean
        return clean

    @tool
    def get_submittals(
        project_id: str,
        status: Optional[str] = None,
        submittal_type: Optional[str] = None,
        responsible_company: Optional[str] = None,
        search: Optional[str] = None,
        include_previous_revisions: bool = False,
        start: int = 0,
        limit: int = 50,
    ) -> dict:
        """Get filtered list of submittals from the register.

        Use filters to narrow results. Multiple filters are AND-combined.
        For status, use exact values from the schema (e.g., 'Active', 'Completed').
        For submittal_type, use the name from the schema.
        For responsible_company, use the company name from the schema.

        Args:
            project_id: The Zepth project ID
            status: Status filter (name from schema)
            submittal_type: Submittal type filter (name from schema)
            responsible_company: Responsible company filter (name from schema)
            search: Free text search across submittal fields
            include_previous_revisions: Include older revisions (default False)
            start: Offset for pagination (starts at 0)
            limit: Results per page (default 50)
        """
        pid = int(project_id)

        # Ensure schema is cached
        if pid not in _schema_cache:
            get_submittal_schema.invoke(project_id)

        schema = _schema_cache[pid]

        body = build_submittal_filter_request(
            project_id=pid,
            user_id=auth.user_id,
            schema_cache=schema,
            status=status,
            submittal_type=submittal_type,
            responsible_company=responsible_company,
            search=search,
            include_previous_revisions=include_previous_revisions,
            start=start,
            limit=limit,
        )
        body["token"] = auth.get_valid_token()

        headers = auth.get_auth_headers()
        resp = httpx.post(
            f"{base_url}/submittal/getAllSubmittalItemFilter",
            headers=headers,
            json=body,
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        return transform_submittal_filter_response(resp.json())

    @tool
    def get_submittal_detail(project_id: str, submittal_id: str) -> dict:
        """Get full details for a single submittal including its workflow chain.

        Use the numeric ``id`` returned by get_submittals for submittal_id.

        Args:
            project_id: The Zepth project ID (numeric, e.g. '67')
            submittal_id: The numeric submittal ID (e.g. '336')
        """
        pid = int(project_id)
        sid = int(submittal_id)

        headers = auth.get_auth_headers()
        token = auth.get_valid_token()
        resp = httpx.post(
            f"{base_url}/submittal/view",
            headers=headers,
            json={
                "submittal_id": sid,
                "project_id": pid,
                "user_id": str(auth.user_id),
                "token": token,
            },
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        payload = resp.json()

        # Return a clean error dict instead of raising, so the agent can
        # explain the problem to the user rather than causing a 500.
        if payload.get("status") != "success":
            return {"error": payload.get("message", "Submittal not found")}

        return transform_submittal_detail_response(payload)

    @tool
    def get_ball_in_court(
        project_id: str,
        user_name: Optional[str] = None,
        status: Optional[str] = None,
        submittal_type: Optional[str] = None,
        search: Optional[str] = None,
    ) -> dict:
        """Get pending action items (ball-in-court) for submittals.

        Shows which submittals are waiting for action from a specific user
        or across the project.

        Args:
            project_id: The Zepth project ID
            user_name: Filter by user name who has the ball in their court
            status: Filter by submittal status
            submittal_type: Filter by submittal type
            search: Free text search
        """
        pid = int(project_id)

        # Ensure schema is cached for ID resolution
        if pid not in _schema_cache:
            get_submittal_schema.invoke(project_id)

        schema = _schema_cache[pid]

        from backend.tools.submittal_middleware import _resolve_ids

        type_ids = _resolve_ids(submittal_type, schema.get("types", []))
        status_ids = _resolve_ids(status, schema.get("statuses", []))

        body: dict = {
            "project_id": pid,
            "user_id": str(auth.user_id),
            "type_filter": type_ids[0] if type_ids else 0,
            "responsible_company": 0,
            "status_filter": status_ids[0] if status_ids else -1,
            "created_users": [],
            "search_keywords": search or "",
            "token": auth.get_valid_token(),
        }

        headers = auth.get_auth_headers()
        resp = httpx.post(
            f"{base_url}/submittal/get-ball-in-court-submittal",
            headers=headers,
            json=body,
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        result = transform_ball_in_court_response(resp.json())

        # Client-side filter by user_name if provided
        if user_name:
            user_lower = user_name.lower()
            result["items"] = [
                item for item in result["items"]
                if user_lower in (item.get("ball_in_court") or "").lower()
            ]
            result["total"] = len(result["items"])

        return result

    return [get_submittal_schema, get_submittals, get_submittal_detail, get_ball_in_court]
