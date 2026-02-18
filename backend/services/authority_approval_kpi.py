"""Deterministic Authority Approval KPI computation (no LLM). Calls Zepth APIs."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from backend.auth.manager import AuthManager

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0)

# Trackers published more than 90 days ago are considered stale
_STALE_DAYS = 90


def compute_authority_approval_kpis(
    auth_manager: AuthManager,
    base_url: str,
    project_id: int,
) -> dict:
    """Compute 3 authority approval KPIs by querying Zepth APIs.

    Returns:
        {project_id, timestamp, kpis: {draft_trackers, stale_trackers, avg_publish_version}}
    """
    headers = auth_manager.get_auth_headers()
    now = datetime.now(timezone.utc)
    today = now.date()

    # Fetch all authority approval trackers
    resp = httpx.post(
        f"{base_url}/authority-approval-tracker/getAuthorityApprovals",
        headers=headers,
        json={
            "project_id": project_id,
            "user_id": auth_manager.user_id,
            "token": auth_manager.get_valid_token(),
        },
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    raw = resp.json()

    if raw.get("status") != "success":
        raise ValueError(raw.get("message", "Authority approvals query failed"))

    data = raw.get("data", [])
    if not isinstance(data, list):
        data = []

    draft_count = 0
    stale_count = 0
    published_versions: list[int] = []

    for item in data:
        if not isinstance(item, dict):
            continue

        is_published = item.get("is_published", 0)

        if is_published != 1:
            draft_count += 1
        else:
            # Check for stale: published_on older than 90 days
            published_on = item.get("published_on", "")
            if published_on:
                try:
                    # Try multiple date formats
                    pub_date = None
                    for fmt in ["%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%Y-%m-%d %H:%M:%S"]:
                        try:
                            pub_date = datetime.strptime(published_on, fmt).date()
                            break
                        except ValueError:
                            continue
                    if pub_date and (today - pub_date).days > _STALE_DAYS:
                        stale_count += 1
                except (ValueError, TypeError):
                    pass

            # Collect version numbers for average
            version = item.get("published_version")
            if version is not None:
                try:
                    published_versions.append(int(version))
                except (ValueError, TypeError):
                    pass

    # Compute average publish version
    avg_version = 0.0
    if published_versions:
        avg_version = round(sum(published_versions) / len(published_versions), 1)

    return {
        "project_id": project_id,
        "timestamp": now.isoformat(),
        "kpis": {
            "draft_trackers": {
                "value": draft_count,
                "description": "Approval trackers in draft status (not yet published)",
            },
            "stale_trackers": {
                "value": stale_count,
                "description": "Published trackers not updated in >90 days",
            },
            "avg_publish_version": {
                "value": avg_version,
                "description": "Average version number across published trackers",
            },
        },
    }
