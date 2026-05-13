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

    The Express route is mounted at ``/api/user_management/memberDetails`` (not
    ``/user-mgmt/getMember`` — that path doesn't exist) and expects the user
    being queried as ``invitation_user_id``. The response is wrapped:
    ``{data: {users_profile: {first_name, last_name, email}, company_details:
    {name, …}, clientProjects: […]}}``.
    """
    url = f"{auth.base_url}/user_management/memberDetails"
    payload = {
        "client_id": int(auth.client_id) if auth.client_id else 0,
        # The endpoint accepts ``invitation_user_id`` and falls back to the
        # token's bound user when omitted. We pass it explicitly so the same
        # auth context can also look up another user later if we extend the
        # caller.
        "invitation_user_id": str(auth.user_id),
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

    # The wrapper looks like ``{status, message, code, data: {...}}``.
    inner = data.get("data", data) if isinstance(data, dict) else data
    if isinstance(inner, list):
        inner = inner[0] if inner else {}
    if not isinstance(inner, dict):
        logger.warning("Unexpected user profile response shape: %s", type(inner))
        return None

    # The actual user fields live under ``users_profile`` in the new shape.
    # Keep a flat fallback so a future endpoint change that drops the nesting
    # still works.
    up = inner.get("users_profile")
    source = up if isinstance(up, dict) else inner
    company_details = inner.get("company_details")
    company_name = ""
    if isinstance(company_details, dict):
        company_name = company_details.get("name", "") or ""

    profile = {
        "user_id": str(auth.user_id),
        "first_name": source.get("first_name") or source.get("firstName") or "",
        "last_name": source.get("last_name") or source.get("lastName") or "",
        "email": source.get("email") or source.get("email_id") or "",
        "designation": source.get("designation") or source.get("role") or "",
        "company_name": company_name
            or source.get("company_name")
            or source.get("companyName")
            or "",
    }

    full_name = f"{profile['first_name']} {profile['last_name']}".strip()
    logger.info("Fetched profile for user %s: %s <%s>", auth.user_id, full_name, profile["email"])
    return profile
