"""Deterministic submittal KPI computation (no LLM). Calls Zepth Submittal APIs."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from backend.auth.manager import AuthManager

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0)

# Status ID 1 = Active / Open
_OPEN_STATUS_ID = 1


def compute_submittal_kpis(
    auth_manager: AuthManager,
    base_url: str,
    project_id: int,
) -> dict:
    """Compute 3 submittal KPIs by querying Zepth Submittal APIs.

    Returns:
        {project_id, timestamp, kpis: {open_submittals, overdue_submittals, ball_in_court_items}}
    """
    headers = auth_manager.get_auth_headers()
    now = datetime.now(timezone.utc)
    today = now.date()

    # -------------------------------------------------------------------
    # KPI 1 & 2: Open Submittals + Overdue Submittals
    # Fetch all submittals (status_filter=-1 means all statuses)
    # -------------------------------------------------------------------
    filter_body = {
        "project_id": project_id,
        "user_id": str(auth_manager.user_id),
        "get_previous_revision": 0,
        "type_filter": 0,
        "status_filter": -1,
        "responsible_company": 0,
        "created_filter": 0,
        "start": 0,
        "length": 500,
        "search_keywords": "",
        "columns": [{}],
        "draw": 0,
        "token": auth_manager.get_valid_token(),
    }

    resp = httpx.post(
        f"{base_url}/submittal/getAllSubmittalItemFilter",
        headers=headers,
        json=filter_body,
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    raw = resp.json()

    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Submittal filter query failed"))

    data = raw["data"]
    records = data.get("data", []) if isinstance(data, dict) else []

    open_count = 0
    overdue_count = 0

    for item in records:
        if not isinstance(item, dict):
            continue

        status = item.get("status")
        if status == _OPEN_STATUS_ID:
            open_count += 1

            # Check if this open submittal is overdue (required_date < today)
            required_date = item.get("required_date", item.get("required_on_site", ""))
            if required_date:
                try:
                    rd = datetime.fromisoformat(str(required_date)).date()
                    if rd < today:
                        overdue_count += 1
                except (ValueError, TypeError):
                    continue

    # -------------------------------------------------------------------
    # KPI 3: Ball-in-Court Items (graceful — first 2 KPIs still work if
    # this API returns empty body or fails)
    # -------------------------------------------------------------------
    bic_total = 0
    try:
        bic_body = {
            "project_id": project_id,
            "user_id": str(auth_manager.user_id),
            "type_filter": 0,
            "responsible_company": 0,
            "status_filter": -1,
            "created_users": [],
            "search_keywords": "",
            "token": auth_manager.get_valid_token(),
        }

        resp2 = httpx.post(
            f"{base_url}/submittal/get-ball-in-court-submittal",
            headers=headers,
            json=bic_body,
            timeout=_TIMEOUT,
        )

        logger.info(
            "BIC API response: status=%d, content_length=%d",
            resp2.status_code, len(resp2.content),
        )

        resp2.raise_for_status()

        # Guard against empty response body
        if resp2.content and resp2.content.strip():
            bic_raw = resp2.json()

            # Top-level status check
            if bic_raw.get("status") == "success" and "data" in bic_raw:
                bic_data = bic_raw["data"]

                # The data itself may have a nested "total" or the items in "sub_item"
                if isinstance(bic_data, dict):
                    bic_total = bic_data.get("total", 0)
                    # Fallback: count sub_item list if total is missing/zero
                    if not bic_total:
                        sub_items = bic_data.get("sub_item", [])
                        if isinstance(sub_items, list):
                            bic_total = len(sub_items)
                    logger.info("BIC total extracted: %d", bic_total)
                elif isinstance(bic_data, list):
                    bic_total = len(bic_data)
                    logger.info("BIC total from list length: %d", bic_total)
            else:
                logger.warning(
                    "BIC API returned status=%s, message=%s",
                    bic_raw.get("status"), bic_raw.get("message"),
                )
        else:
            logger.warning("Ball-in-court API returned empty body for project %s", project_id)
    except Exception:
        logger.warning("Ball-in-court API failed for project %s, using 0", project_id, exc_info=True)

    return {
        "project_id": project_id,
        "timestamp": now.isoformat(),
        "kpis": {
            "open_submittals": {
                "value": open_count,
                "description": "Submittals with active/open status",
            },
            "overdue_submittals": {
                "value": overdue_count,
                "description": "Open submittals past their required date",
            },
            "ball_in_court_items": {
                "value": bic_total,
                "description": "Submittals awaiting action",
            },
        },
    }
