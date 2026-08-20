"""HTTP seams between the AI manager and Zepth Core (internal-secret auth).

Every call fails soft: an unreachable Core degrades the manager to silence —
it never raises into the event handler or the tick.
"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from backend.config import get_settings

logger = logging.getLogger(__name__)


def _base() -> str:
    s = get_settings()
    return s.rfi_ai_callback_base_url or s.zepth_base_url


def _post(path: str, payload: dict, timeout: float = 30.0) -> Any:
    settings = get_settings()
    try:
        r = httpx.post(
            f"{_base()}{path}",
            json=payload,
            headers={
                "Content-Type": "application/json",
                "X-Internal-Secret": settings.zepth_webhook_secret,
            },
            timeout=timeout,
        )
        r.raise_for_status()
        return r.json()
    except Exception as e:
        logger.warning("[RFI-MANAGER] POST %s failed: %s", path, e)
        return None


def get_manager_data(rfi_id: str | int) -> dict | None:
    """One call: the rfi row + latest workflow instance + step instances (with names)."""
    j = _post("/request-for-information/managerData", {"rfi_id": str(rfi_id)})
    return (j or {}).get("data")


def get_state(rfi_id: str | int) -> dict | None:
    j = _post("/request-for-information/processState/get", {"rfi_id": str(rfi_id)})
    return (j or {}).get("data")


def upsert_state(rfi_id: str | int, patch: dict) -> bool:
    j = _post("/request-for-information/processState/upsert", {"rfi_id": str(rfi_id), "patch": patch})
    return bool(j and j.get("status") == "success")


def list_active_states() -> list[dict]:
    j = _post("/request-for-information/processState/listActive", {})
    return (j or {}).get("data") or []


def bootstrap_missing() -> list[dict]:
    """Open RFIs with no state row yet (pre-Tool-5 RFIs and lost pings)."""
    j = _post("/request-for-information/processState/bootstrap", {})
    return (j or {}).get("data") or []


def notify(
    *,
    recipient_user_id: int,
    project_id: int | None,
    item_id: int,
    type_: str,
    severity: str,
    title: str,
    body: str,
    dedupe_key: str,
) -> bool:
    """Every send goes through the Messenger — the manager never messages anyone directly."""
    j = _post(
        "/user-notifications/notify",
        {
            "recipient_user_id": recipient_user_id,
            "project_id": project_id,
            "module": "rfis",
            "item_id": item_id,
            "type": type_,
            "severity": severity,
            "title": title,
            "body": body,
            "item_url": f"/rfis/{item_id}",
            "dedupe_key": dedupe_key,
        },
        timeout=10.0,
    )
    return bool(j and j.get("status") == "success")
