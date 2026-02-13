"""Deterministic KPI computation (no LLM). Calls Zepth APIs directly."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import httpx

from backend.auth.manager import AuthManager
from backend.tools.middleware import transform_filter_response

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0)

# Status IDs for "Pending Review" group
_PENDING_REVIEW_IDS = [225, 226]  # Issued For Review, Forwarded To Reviewer


def compute_dashboard_kpis(
    auth_manager: AuthManager,
    base_url: str,
    project_id: int,
) -> dict:
    """Compute the 3 dashboard KPIs by querying Zepth APIs.

    Returns:
        {project_id, timestamp, kpis: {documents_pending_review, overdue_document_reviews, documents_uploaded_24h}}
    """
    headers = auth_manager.get_auth_headers()
    now = datetime.now(timezone.utc)

    # ---------------------------------------------------------------
    # KPI 1 & 2: Documents Pending Review + Overdue
    # ---------------------------------------------------------------
    pending_body = {
        "project_id": project_id,
        "user_id": str(auth_manager.user_id),
        "page": 1,
        "length": 50,
        "sort_column_idx": None,
        "sort_by": "desc",
        "filter_type": "",
        "advanced_search_text": "",
        "document_no": "",
        "name": "",
        "revision": "",
        "type": [],
        "discipline": [],
        "status": _PENDING_REVIEW_IDS,
        "stage": [],
        "get_previous_check": 0,
        "token": auth_manager.get_valid_token(),
    }

    resp = httpx.post(
        f"{base_url}/document-register/filterDocs",
        headers=headers,
        json=pending_body,
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    pending_data = resp.json()

    pending_count = pending_data.get("document_count", 0)

    # Count overdue: created_at older than 7 days
    overdue_count = 0
    cutoff = now - timedelta(days=7)
    for doc in pending_data.get("data", []):
        created_at = doc.get("created_at", "")
        if not created_at:
            continue
        try:
            doc_dt = datetime.fromisoformat(created_at)
            if doc_dt < cutoff:
                overdue_count += 1
        except ValueError:
            continue

    # ---------------------------------------------------------------
    # KPI 3: Documents Uploaded in Last 24 Hours
    # ---------------------------------------------------------------
    recent_body = {
        "project_id": project_id,
        "user_id": str(auth_manager.user_id),
        "page": 1,
        "length": 50,
        "sort_column_idx": None,
        "sort_by": "desc",
        "filter_type": "",
        "advanced_search_text": "",
        "document_no": "",
        "name": "",
        "revision": "",
        "type": [],
        "discipline": [],
        "status": [],
        "stage": [],
        "get_previous_check": 0,
        "token": auth_manager.get_valid_token(),
    }

    resp2 = httpx.post(
        f"{base_url}/document-register/filterDocs",
        headers=headers,
        json=recent_body,
        timeout=_TIMEOUT,
    )
    resp2.raise_for_status()
    recent_data = resp2.json()

    uploaded_24h = 0
    cutoff_24h = now - timedelta(hours=24)
    for doc in recent_data.get("data", []):
        created_at = doc.get("created_at", "")
        if not created_at:
            continue
        try:
            doc_dt = datetime.fromisoformat(created_at)
            if doc_dt >= cutoff_24h:
                uploaded_24h += 1
        except ValueError:
            continue

    return {
        "project_id": project_id,
        "timestamp": now.isoformat(),
        "kpis": {
            "documents_pending_review": {
                "value": pending_count,
                "description": "Documents with status Issued For Review or Forwarded To Reviewer",
            },
            "overdue_document_reviews": {
                "value": overdue_count,
                "description": "Documents pending review for more than 7 days",
            },
            "documents_uploaded_24h": {
                "value": uploaded_24h,
                "description": "New documents added to register in last 24 hours",
            },
        },
    }
