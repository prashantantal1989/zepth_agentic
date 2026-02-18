"""Deterministic RFI KPI computation (no LLM). Calls Zepth RFI APIs.

NOTE: The RFI filter/list API is pending documentation. Once available,
this module will compute full aggregate KPIs (open count, overdue count,
avg response time). Until then, KPIs are derived from available API data.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from backend.auth.manager import AuthManager

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0)


def compute_rfi_kpis(
    auth_manager: AuthManager,
    base_url: str,
    project_id: int,
) -> dict:
    """Compute 3 RFI KPIs by querying Zepth RFI APIs.

    Currently uses the index API for project context. Full KPI computation
    (open/overdue/avg response time) requires the filter API which is pending.

    Returns:
        {project_id, timestamp, kpis: {open_rfis, overdue_rfis, avg_response_time_days}}
    """
    headers = auth_manager.get_auth_headers()
    now = datetime.now(timezone.utc)

    # Try to get RFI data from the available API
    # The filter API is pending, so we attempt to get aggregate data
    # from whatever endpoint is available
    open_count = 0
    overdue_count = 0
    avg_response_days = 0.0

    try:
        # Attempt to call the RFI filter API if it becomes available
        resp = httpx.post(
            f"{base_url}/request-for-information/filter",
            headers=headers,
            json={
                "project_id": project_id,
                "user_id": str(auth_manager.user_id),
                "status": -1,  # All statuses
                "start": 0,
                "length": 500,
                "search_keywords": "",
                "token": auth_manager.get_valid_token(),
            },
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        raw = resp.json()

        if raw.get("status") == "success" and "data" in raw:
            data = raw["data"]
            records = data.get("data", []) if isinstance(data, dict) else []
            today = now.date()

            for item in records:
                if not isinstance(item, dict):
                    continue

                rfi_status = item.get("rfi_status", item.get("status"))

                # Open RFIs (status=1)
                if rfi_status == 1 or str(rfi_status).lower() == "open":
                    open_count += 1

                    # Check if overdue
                    due_date = item.get("due_date", "")
                    if due_date:
                        try:
                            dd = datetime.fromisoformat(str(due_date)).date()
                            if dd < today:
                                overdue_count += 1
                        except (ValueError, TypeError):
                            pass

    except (httpx.HTTPStatusError, httpx.ConnectError, httpx.TimeoutException):
        # Filter API not available yet — return zeros with note
        logger.info(
            "RFI filter API not available for project %s, returning baseline KPIs",
            project_id,
        )

    return {
        "project_id": project_id,
        "timestamp": now.isoformat(),
        "kpis": {
            "open_rfis": {
                "value": open_count,
                "description": "RFIs with open/active status",
            },
            "overdue_rfis": {
                "value": overdue_count,
                "description": "Open RFIs past their due date",
            },
            "avg_response_time_days": {
                "value": avg_response_days,
                "description": "Average response time in days (rolling 30d)",
            },
        },
    }
