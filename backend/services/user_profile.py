"""Fetch the authenticated user's profile from the Zepth API."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from backend.auth.user_token import UserTokenAuth

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(connect=10.0, read=15.0, write=10.0, pool=10.0)


def fetch_user_profile(auth: UserTokenAuth) -> dict[str, Any] | None:
    """Call Zepth API to get the current user's profile.

    Returns a dict with keys: user_id, first_name, last_name, email,
    designation, company_name.  Returns None on any failure (graceful fallback).
    """
    url = f"{auth.base_url}/user-mgmt/getMember"
    payload = {
        "client_id": int(auth.client_id) if auth.client_id else 0,
        "user_id": str(auth.user_id),
        "token": auth.get_valid_token(),
    }
    headers = auth.get_auth_headers()

    logger.info(
        "Fetching user profile: url=%s, user_id=%s, client_id=%s",
        url, auth.user_id, auth.client_id,
    )

    try:
        resp = httpx.post(url, headers=headers, json=payload, timeout=_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        logger.exception("Failed to fetch user profile for user_id=%s", auth.user_id)
        return None

    # Navigate nested response structure (same pattern as projects API)
    inner = data.get("data", data) if isinstance(data, dict) else data
    member = inner.get("data", inner) if isinstance(inner, dict) else inner

    # If we get a list, take the first entry
    if isinstance(member, list):
        member = member[0] if member else {}
    if not isinstance(member, dict):
        logger.warning("Unexpected user profile response shape: %s", type(member))
        return None

    profile = {
        "user_id": str(auth.user_id),
        "first_name": member.get("first_name") or member.get("firstName") or "",
        "last_name": member.get("last_name") or member.get("lastName") or "",
        "email": member.get("email") or member.get("email_id") or "",
        "designation": member.get("designation") or member.get("role") or "",
        "company_name": member.get("company_name") or member.get("companyName") or "",
    }

    full_name = f"{profile['first_name']} {profile['last_name']}".strip()
    logger.info("Fetched profile for user %s: %s <%s>", auth.user_id, full_name, profile["email"])
    return profile
