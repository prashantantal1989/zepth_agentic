"""Zepth Core Site Observations tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_site_observations_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_site_observations agent."""

    _base = base_url.rstrip("/")

    def _auth_body() -> dict:
        return {"token": auth.get_valid_token(), "user_id": str(auth.user_id)}

    def _is_error(raw) -> bool:
        if not isinstance(raw, dict):
            return False
        return "error" in raw or raw.get("status") == "error" or raw.get("status") is False

    def _data(raw, default):
        if isinstance(raw, dict) and "data" in raw:
            return raw["data"]
        return default

    @tool
    def get_core_site_observations_list(
        project_id: str,
        status: Optional[str] = None,
        category: Optional[str] = None,
        observed_by: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """List site observations for a project with optional filters.

        Args:
            project_id: The project ID
            status: Filter by status — 'open' / 'closed'
            category: Filter by category — 'positive' / 'negative' / 'neutral'
            observed_by: Filter by observer user ID
            date_from: Start date YYYY-MM-DD
            date_to: End date YYYY-MM-DD
            page: Page number (1-based). Default: 1
            page_size: Items per page. Default: 20.
        """
        pid = int(project_id)
        body: dict = {**_auth_body(), "project_id": pid, "page": page, "page_size": page_size}
        if status:
            body["status"] = status
        if category:
            body["category"] = category
        if observed_by is not None:
            body["observed_by"] = observed_by
        if date_from:
            body["date_from"] = date_from
        if date_to:
            body["date_to"] = date_to

        raw = safe_request(
            "POST", f"{_base}/site-observations/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core site observations",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list site observations"}

        data_obj = _data(raw, {})
        items = data_obj.get("records", []) if isinstance(data_obj, dict) else []
        total = data_obj.get("total", 0) if isinstance(data_obj, dict) else 0

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "observation_number": r.get("observation_number", ""),
                "title": r.get("title", ""),
                "category": r.get("category", ""),
                "status": r.get("status", ""),
                "observed_by": r.get("observed_by", ""),
                "observed_date": r.get("observed_date", ""),
            })

        return {"total": total, "page": page, "page_size": page_size, "site_observations": records}

    @tool
    def get_core_site_observation_detail(observation_id: str) -> dict:
        """Get full details for a single site observation.

        Args:
            observation_id: Numeric observation ID
        """
        rid = int(observation_id)
        raw = safe_request(
            "POST", f"{_base}/site-observations/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core site observation details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch site observation"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        observed_by = r.get("observed_by") or {}
        observed_by_name = observed_by.get("name", "") if isinstance(observed_by, dict) else str(observed_by)

        return {
            "id": r.get("id"),
            "observation_number": r.get("observation_number", ""),
            "title": r.get("title", ""),
            "description": r.get("description", ""),
            "category": r.get("category", ""),
            "status": r.get("status", ""),
            "observed_by": observed_by_name,
            "observed_date": r.get("observed_date", ""),
            "action_required": r.get("action_required", ""),
            "attachments": r.get("attachments", []),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_site_observations_list, get_core_site_observation_detail]
