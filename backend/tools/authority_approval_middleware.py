"""Response transforms for Zepth Authority Approval APIs."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Transform: /authority-approval-tracker/index  →  project context
# ---------------------------------------------------------------------------

def transform_authority_index_response(raw: dict) -> dict:
    """Extract project context and user role from the index response."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Authority approval index query failed"))

    data = raw["data"]

    return {
        "project_id": data.get("project_id"),
        "project_name": data.get("project_name", ""),
        "project_code": data.get("project_code", ""),
        "module": data.get("module", "authority_approval_log"),
        "module_id": data.get("module_id"),
        "user_role": {
            "is_admin": bool(data.get("is_admin", False)),
            "approval_role": data.get("approval_role", 0),
        },
    }


# ---------------------------------------------------------------------------
# Transform: /authority-approval-tracker/getAuthorityApprovals  →  tracker list
# ---------------------------------------------------------------------------

def _parse_mongo_date(date_obj: Any) -> str | None:
    """Parse MongoDB date format or string date to ISO date string."""
    if not date_obj:
        return None
    if isinstance(date_obj, dict):
        # MongoDB format: {"$date": {"$numberLong": "1698312297000"}}
        inner = date_obj.get("$date", {})
        if isinstance(inner, dict):
            ts = inner.get("$numberLong")
            if ts:
                try:
                    return datetime.fromtimestamp(int(ts) / 1000).strftime("%Y-%m-%d")
                except (ValueError, TypeError, OSError):
                    return None
        elif isinstance(inner, (int, float)):
            try:
                return datetime.fromtimestamp(inner / 1000).strftime("%Y-%m-%d")
            except (ValueError, TypeError, OSError):
                return None
    if isinstance(date_obj, str):
        # Try parsing "2023-10-26 09:24:57" or "May 25, 2023"
        for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%B %d, %Y", "%b %d, %Y"]:
            try:
                return datetime.strptime(date_obj, fmt).strftime("%Y-%m-%d")
            except ValueError:
                continue
        return date_obj
    return None


def transform_authority_approvals_response(raw: dict) -> dict:
    """Transform raw authority approvals response into clean tracker list."""
    if raw.get("status") != "success":
        raise ValueError(raw.get("message", "Authority approvals query failed"))

    data = raw.get("data", [])
    if not isinstance(data, list):
        data = []

    trackers: list[dict[str, Any]] = []
    published_count = 0
    draft_count = 0

    for item in data:
        if not isinstance(item, dict):
            continue

        is_published = item.get("is_published", 0)
        status = "published" if is_published == 1 else "draft"

        if is_published == 1:
            published_count += 1
        else:
            draft_count += 1

        # Parse dates
        created_at = item.get("created_at", "")
        created_date = _parse_mongo_date(created_at) or created_at

        published_on = item.get("published_on")
        published_date = _parse_mongo_date(published_on) if published_on else None

        trackers.append({
            "id": item.get("_id", item.get("id", "")),
            "name": item.get("tracker_name", ""),
            "status": status,
            "created_by": item.get("createdby", ""),
            "created_at": created_date,
            "published_by": item.get("published_by") if is_published == 1 else None,
            "published_on": published_date,
            "version": item.get("published_version") if is_published == 1 else None,
        })

    return {
        "total_trackers": len(trackers),
        "published_count": published_count,
        "draft_count": draft_count,
        "trackers": trackers,
    }
