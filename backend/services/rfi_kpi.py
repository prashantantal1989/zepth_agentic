"""Deterministic RFI KPI computation (no LLM). Calls Zepth RFI APIs.

Uses the getRfiList API to fetch all RFIs for a project and compute
aggregate KPIs: open count, overdue count, and average response time.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from backend.auth.manager import AuthManager

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0)

# List API status codes: 0=Draft, 1=Submitted, 2=Revise & Resubmit, 3=Open, 4=Closed
_OPEN_STATUS = 3
_CLOSED_STATUS = 4


def compute_rfi_kpis(
    auth_manager: AuthManager,
    base_url: str,
    project_id: int,
) -> dict:
    """Compute 3 RFI KPIs by querying the getRfiList API.

    Returns:
        {project_id, timestamp, kpis: {open_rfis, overdue_rfis, avg_response_time_days}}
    """
    headers = auth_manager.get_auth_headers()
    now = datetime.now(timezone.utc)

    open_count = 0
    overdue_count = 0
    avg_response_days = 0.0

    try:
        resp = httpx.post(
            f"{base_url}/request-for-information/getRfiList",
            headers=headers,
            json={
                "project_id": project_id,
                "user_id": str(auth_manager.user_id),
                "token": auth_manager.get_valid_token(),
                "filter_type": "item",
                "filter_rfi_status": "all",
                "filter_responsible_company": 0,
                "filter_rfi_ball_in_court": 0,
                "bal_filter_rfi_status": "all",
                "bal_filter_responsible_company": 0,
            },
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        raw = resp.json()

        if raw.get("status") == "success" and "data" in raw:
            records = raw["data"].get("rfi_list", [])
            today = now.date()
            response_times: list[float] = []

            for item in records:
                if not isinstance(item, dict):
                    continue

                rfi_status = item.get("rfi_status")

                # Count Open (status 3) RFIs
                if rfi_status == _OPEN_STATUS:
                    open_count += 1

                # Count all overdue RFIs (any status)
                if item.get("over_due") is True or item.get("over_due") == "true":
                    overdue_count += 1

                # Compute response time for closed RFIs
                if rfi_status == _CLOSED_STATUS:
                    created_on = item.get("created_on", "")
                    closed_date = item.get("rfi_closed_date")
                    if created_on and closed_date and closed_date != 0:
                        try:
                            created_dt = datetime.strptime(
                                str(created_on), "%Y-%m-%d %H:%M:%S"
                            )
                            closed_dt = datetime.strptime(
                                str(closed_date), "%Y-%m-%d %H:%M:%S"
                            )
                            delta_days = (closed_dt - created_dt).total_seconds() / 86400
                            if delta_days >= 0:
                                response_times.append(delta_days)
                        except (ValueError, TypeError):
                            pass

            if response_times:
                avg_response_days = round(
                    sum(response_times) / len(response_times), 1
                )

    except (httpx.HTTPStatusError, httpx.ConnectError, httpx.TimeoutException):
        logger.exception(
            "RFI getRfiList API failed for project %s, returning baseline KPIs",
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
                "description": "RFIs past their due date (any status)",
            },
            "avg_response_time_days": {
                "value": avg_response_days,
                "description": "Average response time in days for closed RFIs",
            },
        },
    }
