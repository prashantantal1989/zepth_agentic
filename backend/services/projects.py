"""Fetch all projects the logged-in user has access to from the Zepth API."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from backend.auth.user_token import UserTokenAuth

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0)

_EMPTY_RESULT: dict[str, Any] = {
    "projects": [],
    "portfolio_summary": {
        "total_projects": 0,
        "active_projects": 0,
        "locations": [],
        "project_types": [],
    },
    "subscriptions": {},
}


def _map_status(raw_status: int | str | None) -> str:
    """Convert numeric project status to human-readable string."""
    if raw_status is None:
        return "unknown"
    try:
        return "active" if int(raw_status) == 0 else "inactive"
    except (ValueError, TypeError):
        return str(raw_status)


def _extract_subscriptions(data: dict) -> dict[str, bool]:
    """Extract module subscription flags from the API response top-level data."""
    sub = data.get("subscription", {})
    if not isinstance(sub, dict):
        return {}

    module_keys = [
        "submittal", "risk", "correspondence", "custom_form",
        "cpr", "meet", "transmittal", "document_register",
        "rfi", "daily_log", "gantt", "bim", "portfolio",
    ]
    return {k: bool(sub.get(k)) for k in module_keys if k in sub}


def fetch_user_projects(auth: UserTokenAuth) -> dict[str, Any]:
    """Call Zepth API to get all projects the user can access.

    Returns a dict with keys:
      - projects: list of dicts with 12 fields per project
      - portfolio_summary: aggregate stats across all projects
      - subscriptions: module subscription flags

    Returns a safe fallback dict on any failure (graceful degradation).
    """
    url = f"{auth.base_url}/projects/getallprojectsfrontend"
    payload = {
        "client_id": int(auth.client_id) if auth.client_id else 0,
        "location_filter": "All Locations",
        "token": auth.get_valid_token(),
        "user_id": str(auth.user_id),
    }
    headers = auth.get_auth_headers()

    logger.info(
        "Calling Zepth API: url=%s, client_id=%s (type=%s), user_id=%s (type=%s), token=%s...",
        url,
        payload["client_id"], type(payload["client_id"]).__name__,
        payload["user_id"], type(payload["user_id"]).__name__,
        str(payload["token"])[:20],
    )

    try:
        resp = httpx.post(url, headers=headers, json=payload, timeout=_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        logger.exception("Failed to fetch user projects")
        return dict(_EMPTY_RESULT)

    # Navigate the nested response structure
    inner = data.get("data", data) if isinstance(data, dict) else data
    raw_projects = inner.get("data", inner) if isinstance(inner, dict) else inner
    if not isinstance(raw_projects, list):
        raw_projects = []

    # DEBUG: log raw keys from first project for field mapping validation
    if raw_projects and isinstance(raw_projects[0], dict):
        logger.debug(
            "Raw project keys (first project): %s",
            sorted(raw_projects[0].keys()),
        )

    logger.info(
        "Zepth returned %d raw projects for user %s: %s",
        len(raw_projects),
        auth.user_id,
        [p.get("id") or p.get("project_id") for p in raw_projects if isinstance(p, dict)],
    )

    # Extract subscriptions from top-level data
    subscriptions = _extract_subscriptions(inner if isinstance(inner, dict) else {})

    # Build enriched project list (12 fields per project)
    projects: list[dict[str, Any]] = []
    locations: set[str] = set()
    project_types: set[str] = set()
    active_count = 0

    for proj in raw_projects:
        if not isinstance(proj, dict):
            continue
        project_id = proj.get("project_id") or proj.get("id")
        if project_id is None:
            continue

        project_name = proj.get("project_name") or proj.get("name", "")
        project_code = proj.get("project_code") or proj.get("code", "")
        project_type = proj.get("project_type") or proj.get("type", "")
        description = proj.get("description") or ""
        city = proj.get("city") or ""
        country = proj.get("country") or ""
        currency = proj.get("currency") or ""
        timezone = proj.get("timezone") or proj.get("time_zone") or ""
        start_date = proj.get("start_date") or proj.get("startdate") or ""
        end_date = proj.get("end_date") or proj.get("enddate") or ""
        raw_status = proj.get("status")
        status = _map_status(raw_status)
        owner = proj.get("owner") or proj.get("project_owner") or ""

        projects.append({
            "project_id": str(project_id),
            "project_name": project_name,
            "project_code": project_code,
            "project_type": project_type,
            "description": description,
            "city": city,
            "country": country,
            "currency": currency,
            "timezone": timezone,
            "start_date": str(start_date) if start_date else "",
            "end_date": str(end_date) if end_date else "",
            "status": status,
            "owner": owner,
        })

        # Accumulate portfolio stats
        if status == "active":
            active_count += 1
        if city:
            locations.add(city)
        if project_type:
            project_types.add(project_type)

    portfolio_summary = {
        "total_projects": len(projects),
        "active_projects": active_count,
        "locations": sorted(locations),
        "project_types": sorted(project_types),
    }

    logger.info("Fetched %d projects for user %s", len(projects), auth.user_id)
    return {
        "projects": projects,
        "portfolio_summary": portfolio_summary,
        "subscriptions": subscriptions,
    }
