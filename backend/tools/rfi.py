"""LangChain tool definitions for the RFI Agent.

Factory function returns 2 @tool functions that query Zepth RFI APIs.
Additional tools (get_rfis, get_rfi_ball_in_court) are pending API documentation.
"""

from __future__ import annotations

import logging

import httpx
from langchain_core.tools import tool

from backend.tools.rfi_middleware import (
    transform_rfi_detail_response,
    transform_rfi_index_response,
)

logger = logging.getLogger(__name__)

# Module-level schema cache: {project_id: clean_schema_dict}
_schema_cache: dict[int, dict] = {}

# Shared httpx timeout for slow Zepth APIs
_TIMEOUT = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0)


def create_rfi_tools(auth, base_url: str) -> list:
    """Create and return the RFI tools bound to *auth* and *base_url*.

    Currently returns 2 tools (schema + detail). List and ball-in-court
    tools will be added when their APIs are documented.
    """

    @tool
    def get_rfi_schema(project_id: str) -> dict:
        """Get RFI module schema and project context.

        Call this first to initialize the agent's understanding of the project.
        Returns project metadata, client info, and user role.

        Args:
            project_id: The Zepth project ID (e.g., '67')
        """
        pid = int(project_id)
        if pid in _schema_cache:
            return _schema_cache[pid]

        headers = auth.get_auth_headers()
        token = auth.get_valid_token()
        resp = httpx.post(
            f"{base_url}/request-for-information/index",
            headers=headers,
            json={"project_id": pid, "user_id": auth.user_id, "token": token},
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        clean = transform_rfi_index_response(resp.json())
        _schema_cache[pid] = clean
        return clean

    @tool
    def get_rfi_detail(project_id: str, rfi_id: str) -> dict:
        """Get full details for a single RFI.

        Returns complete RFI metadata including title, status, priority,
        location, approver chain, all reviewer responses, ball-in-court,
        and distribution list.

        Args:
            project_id: The Zepth project ID (e.g., '67')
            rfi_id: The RFI record ID (numeric, e.g., '1')
        """
        pid = int(project_id)
        rid = int(rfi_id)

        headers = auth.get_auth_headers()
        token = auth.get_valid_token()
        resp = httpx.post(
            f"{base_url}/request-for-information/details",
            headers=headers,
            json={
                "rfi_id": rid,
                "project_id": pid,
                "user_id": auth.user_id,
                "token": token,
            },
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        payload = resp.json()

        if payload.get("status") != "success":
            return {"error": payload.get("message", "RFI not found")}

        return transform_rfi_detail_response(payload)

    return [get_rfi_schema, get_rfi_detail]
