"""Centralized HTTP client with error handling for Zepth API calls.

Wraps httpx requests so that timeouts, HTTP errors, and network failures
return structured ``{"error": ...}`` dicts instead of raising exceptions
that crash the agent.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# Default timeout: generous read window for large API responses
DEFAULT_TIMEOUT = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0)

# Extended timeout for paginated/aggregate queries on large datasets
EXTENDED_TIMEOUT = httpx.Timeout(connect=30.0, read=120.0, write=30.0, pool=30.0)


def safe_request(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    json: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
    timeout: httpx.Timeout = DEFAULT_TIMEOUT,
    context: str = "",
) -> Any:
    """Make an HTTP request and return parsed JSON, or an error dict on failure.

    Parameters
    ----------
    method : str
        HTTP method (``"GET"`` or ``"POST"``).
    url : str
        Full URL to call.
    headers, json, params :
        Passed through to ``httpx.request()``.
    timeout :
        ``httpx.Timeout`` instance (defaults to ``DEFAULT_TIMEOUT``).
    context : str
        Short human description of the operation (e.g. ``"filtering docs"``),
        included in error messages to help the agent explain the failure.

    Returns
    -------
    dict | list
        Parsed JSON on success.
    dict
        ``{"error": "<message>"}`` on failure.
    """
    ctx = f" while {context}" if context else ""
    try:
        print(f"\n[DEBUG] {method} {url}")
        if json:
            print(f"[DEBUG] Request body: {json}")
        if params:
            print(f"[DEBUG] Query params: {params}")

        resp = httpx.request(
            method,
            url,
            headers=headers,
            json=json,
            params=params,
            timeout=timeout,
        )
        resp.raise_for_status()
        return resp.json()

    except httpx.TimeoutException:
        msg = f"Request timed out{ctx}. The dataset may be very large — try narrowing your query with more specific filters (e.g. discipline, status, date range)."
        logger.warning("Timeout %s: %s", ctx, url)
        return {"error": msg}

    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status in (401, 403):
            msg = f"Authentication failed{ctx} (HTTP {status}). Your session may have expired — please try again."
        elif status >= 500:
            msg = f"Server error{ctx} (HTTP {status}). The Zepth API is temporarily unavailable — please retry in a moment."
        else:
            msg = f"HTTP error {status}{ctx}. Please check your request parameters and try again."
        logger.warning("HTTP %s %s: %s", status, ctx, url)
        return {"error": msg}

    except httpx.RequestError as exc:
        msg = f"Network error{ctx}: could not reach the server. Please check your connection and try again."
        logger.warning("Network error %s: %s — %s", ctx, url, exc)
        return {"error": msg}
