"""Fetch all projects the logged-in user has access to from the Zepth API."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from backend.auth.user_token import UserTokenAuth

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0)


def fetch_user_projects(auth: UserTokenAuth) -> list[dict[str, Any]]:
    """Call Zepth API to get all projects the user can access.

    Returns a list of dicts with keys: project_id, project_name, project_code.
    Returns an empty list on any failure (graceful fallback).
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
        return []

    projects: list[dict[str, Any]] = []
    inner = data.get("data", data) if isinstance(data, dict) else data
    raw_projects = inner.get("data", inner) if isinstance(inner, dict) else inner
    if not isinstance(raw_projects, list):
        raw_projects = []

    logger.info(
        "Zepth returned %d raw projects for user %s: %s",
        len(raw_projects),
        auth.user_id,
        [p.get("id") or p.get("project_id") for p in raw_projects if isinstance(p, dict)],
    )

    for proj in raw_projects:
        if not isinstance(proj, dict):
            continue
        project_id = proj.get("project_id") or proj.get("id")
        project_name = proj.get("project_name") or proj.get("name", "")
        project_code = proj.get("project_code") or proj.get("code", "")
        if project_id is not None:
            projects.append({
                "project_id": str(project_id),
                "project_name": project_name,
                "project_code": project_code,
            })

    logger.info("Fetched %d projects for user %s", len(projects), auth.user_id)
    return projects
