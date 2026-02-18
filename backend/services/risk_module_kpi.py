"""Deterministic Risk Module KPI computation (no LLM). Calls Zepth Risk APIs."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from backend.auth.manager import AuthManager

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0)


def _get_subdomain(auth) -> str:
    """Extract subdomain from auth object (AuthManager or UserTokenAuth)."""
    # AuthManager stores subdomain on config
    if hasattr(auth, "config") and hasattr(auth.config, "subdomain"):
        return auth.config.subdomain
    # Direct attribute (UserTokenAuth)
    if hasattr(auth, "subdomain") and auth.subdomain:
        return auth.subdomain
    return "zepth"


def _try_dashboard_api(
    headers: dict, base_url: str, project_id: int,
    user_id: int, subdomain: str, token: str,
) -> dict | None:
    """Try /risk/dashboard endpoint. Returns parsed data dict or None on failure."""
    try:
        resp = httpx.post(
            f"{base_url}/risk/dashboard",
            headers=headers,
            json={
                "project_id": project_id,
                "user_id": user_id,
                "subdomain": subdomain,
                "token": token,
            },
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        raw = resp.json()

        if raw.get("status") == "success" and isinstance(raw.get("data"), dict):
            return raw["data"]

        logger.warning(
            "Risk dashboard API returned status=%s, message=%s",
            raw.get("status"), raw.get("message"),
        )
    except Exception:
        logger.warning("Risk dashboard API call failed", exc_info=True)

    return None


def _try_index_api(
    headers: dict, base_url: str, project_id: int,
    user_id: int, subdomain: str, token: str,
) -> dict | None:
    """Try /risk/index endpoint as fallback. Returns parsed data dict or None."""
    try:
        resp = httpx.post(
            f"{base_url}/risk/index",
            headers=headers,
            json={
                "project_id": project_id,
                "user_id": user_id,
                "subdomain": subdomain,
                "token": token,
            },
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        raw = resp.json()

        if raw.get("status") == "success" and isinstance(raw.get("data"), dict):
            return raw["data"]

        logger.warning(
            "Risk index API returned status=%s, message=%s",
            raw.get("status"), raw.get("message"),
        )
    except Exception:
        logger.warning("Risk index API call failed", exc_info=True)

    return None


def compute_risk_module_kpis(
    auth_manager: AuthManager,
    base_url: str,
    project_id: int,
) -> dict:
    """Compute 3 risk module KPIs by querying Zepth Risk APIs.

    Tries /risk/dashboard first, falls back to /risk/index, and returns
    zero-value KPIs if both fail (so the section still renders).

    Returns:
        {project_id, timestamp, kpis: {total_risks, overdue_risks, unassessed_risks}}
    """
    headers = auth_manager.get_auth_headers()
    now = datetime.now(timezone.utc)
    subdomain = _get_subdomain(auth_manager)
    token = auth_manager.get_valid_token()

    logger.info(
        "Fetching risk KPIs for project %s (subdomain=%s)", project_id, subdomain,
    )

    # Try dashboard API first (has risk_count, assessment_count, overdue_count)
    data = _try_dashboard_api(
        headers, base_url, project_id, auth_manager.user_id, subdomain, token,
    )

    # Fallback to index API (may have the same counts)
    if data is None:
        logger.info("Falling back to /risk/index for project %s", project_id)
        data = _try_index_api(
            headers, base_url, project_id, auth_manager.user_id, subdomain, token,
        )

    # Extract counts from whichever API responded (or use zeros)
    if data is not None:
        risk_count = data.get("risk_count", 0)
        assessment_count = data.get("assessment_count", 0)
        overdue_count = data.get("overdue_count", 0)
    else:
        logger.warning(
            "Both risk APIs failed for project %s — returning zero KPIs", project_id,
        )
        risk_count = 0
        assessment_count = 0
        overdue_count = 0

    unassessed_count = risk_count - assessment_count

    logger.info(
        "Risk KPIs: total=%d, overdue=%d, unassessed=%d", risk_count, overdue_count, unassessed_count,
    )

    return {
        "project_id": project_id,
        "timestamp": now.isoformat(),
        "kpis": {
            "total_risks": {
                "value": risk_count,
                "description": "Total risks registered on the project",
            },
            "overdue_risks": {
                "value": overdue_count,
                "description": "Risks overdue for reassessment",
            },
            "unassessed_risks": {
                "value": max(unassessed_count, 0),
                "description": "Risks registered but not yet scored",
            },
        },
    }
