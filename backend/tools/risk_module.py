"""LangChain tool definitions for the Risk Module Agent.

Factory function returns 3 @tool functions that query Zepth Risk Management APIs.
"""

from __future__ import annotations

import logging

import httpx
from langchain_core.tools import tool

from backend.tools.risk_module_middleware import (
    transform_risk_dashboard_response,
    transform_risk_index_response,
    transform_risk_list_response,
)

logger = logging.getLogger(__name__)

# Module-level schema cache: {project_id: clean_schema_dict}
_schema_cache: dict[int, dict] = {}

# Shared httpx timeout for slow Zepth APIs
_TIMEOUT = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0)


def _get_subdomain(auth_obj) -> str:
    """Extract subdomain from auth object (AuthManager or UserTokenAuth)."""
    if hasattr(auth_obj, "config") and hasattr(auth_obj.config, "subdomain"):
        return auth_obj.config.subdomain
    if hasattr(auth_obj, "subdomain") and auth_obj.subdomain:
        return auth_obj.subdomain
    return "zepth"


def create_risk_module_tools(auth, base_url: str, **kwargs) -> list:
    """Create and return the 3 risk module tools bound to *auth* and *base_url*."""

    # Resolve subdomain once at tool creation time
    subdomain = _get_subdomain(auth)

    @tool
    def get_risk_dashboard(project_id: str) -> dict:
        """Get risk register summary statistics and filter vocabularies.

        Returns total risk count, assessed count, overdue count, unassessed
        count, companies, stages, categories, and risk type configuration.

        Call this first to understand the project's risk landscape.

        Args:
            project_id: The Zepth project ID (e.g., '67')
        """
        pid = int(project_id)

        headers = auth.get_auth_headers()
        token = auth.get_valid_token()

        try:
            resp = httpx.post(
                f"{base_url}/risk/dashboard",
                headers=headers,
                json={
                    "project_id": pid,
                    "user_id": str(auth.user_id),
                    "subdomain": subdomain,
                    "token": token,
                },
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:
            logger.exception("Risk dashboard API failed for project %s", pid)
            return {"error": f"Risk dashboard API failed: {exc}"}

        if payload.get("status") != "success":
            return {"error": payload.get("message", payload.get("detail", "Risk dashboard query failed"))}

        result = transform_risk_dashboard_response(payload)
        _schema_cache[pid] = result
        return result

    @tool
    def get_risk_schema(project_id: str) -> dict:
        """Get risk scoring definitions (likelihood + 7 consequence scales).

        Returns the complete risk scoring framework used to interpret risk
        severity. Use this to translate numeric scores to human-readable
        labels when explaining risk data to users.

        Args:
            project_id: The Zepth project ID (e.g., '67')
        """
        pid = int(project_id)

        headers = auth.get_auth_headers()
        token = auth.get_valid_token()

        try:
            resp = httpx.post(
                f"{base_url}/risk/index",
                headers=headers,
                json={
                    "project_id": pid,
                    "user_id": str(auth.user_id),
                    "subdomain": subdomain,
                    "token": token,
                },
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:
            logger.exception("Risk index API failed for project %s", pid)
            return {"error": f"Risk index API failed: {exc}"}

        if payload.get("status") != "success":
            return {"error": payload.get("message", payload.get("detail", "Risk index query failed"))}

        result = transform_risk_index_response(payload)

        # Merge with existing cache
        _schema_cache[pid] = {**_schema_cache.get(pid, {}), **result}
        return result

    @tool
    def get_risk_list(project_id: str) -> dict:
        """Get all individual risk records with detailed scores and mitigations.

        Returns every risk in the register with category, likelihood,
        consequence scores, overall_risk_score, severity_band, triggers,
        and mitigations. Use this when the user asks about specific risks,
        wants to filter by category/stage/company, or needs individual
        risk details.

        Args:
            project_id: The Zepth project ID (e.g., '67')
        """
        pid = int(project_id)

        headers = auth.get_auth_headers()
        token = auth.get_valid_token()

        try:
            resp = httpx.post(
                f"{base_url}/risk/getallrisk",
                headers=headers,
                json={
                    "project_id": pid,
                    "user_id": str(auth.user_id),
                    "token": token,
                },
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:
            logger.exception("Risk list API failed for project %s", pid)
            return {"error": f"Risk list API failed: {exc}"}

        if payload.get("status") != "success":
            return {"error": payload.get("message", payload.get("detail", "Risk list query failed"))}

        return transform_risk_list_response(payload)

    return [get_risk_dashboard, get_risk_schema, get_risk_list]
