"""Response transforms for Zepth RFI APIs."""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Status / code mappings
# ---------------------------------------------------------------------------

RFI_STATUS_MAP = {1: "Open", 0: "Closed", 2: "Draft"}
PRIORITY_MAP = {1: "Normal", 2: "High", 3: "Urgent"}
REQUEST_TYPE_MAP = {1: "Information", 2: "Clarification", 3: "Approval", 4: "Other"}
IMPACT_MAP = {1: "Yes", 2: "No", 3: "Unknown"}
RESPONSE_TYPE_MAP = {0: "Rejected", 1: "Approved", 2: "Approved as Noted", 3: "For Record Only"}

# The list API uses different status codes than the detail API
RFI_LIST_STATUS_MAP = {1: "Submitted", 3: "Open", 4: "Closed"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _strip_html(html_str: str) -> str:
    """Remove HTML tags and decode entities."""
    if not html_str:
        return ""
    clean = re.sub(r"<[^>]+>", " ", html_str)
    return re.sub(r"\s+", " ", clean).strip()


def _parse_date(date_str: str | None) -> str | None:
    """Parse various date formats to ISO 8601."""
    if not date_str:
        return None
    for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%A, %d %b %Y"]:
        try:
            return datetime.strptime(date_str, fmt).isoformat() + "Z"
        except ValueError:
            continue
    return date_str


# ---------------------------------------------------------------------------
# Transform: /request-for-information/index  →  project context
# ---------------------------------------------------------------------------

def transform_rfi_index_response(raw: dict) -> dict:
    """Strip bloat from index response. Extract agent-relevant fields."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "RFI index query failed"))

    data = raw["data"]
    client = {}
    client_list = data.get("client_details", [])
    if isinstance(client_list, list) and client_list:
        client = client_list[0] if isinstance(client_list[0], dict) else {}

    return {
        "user_id": data.get("user_id"),
        "role": data.get("role"),
        "project_id": data.get("project_id"),
        "project_code": data.get("project_code", ""),
        "project_name": data.get("project_name", ""),
        "client": {
            "company_name": client.get("company_name", ""),
            "contact_name": f"{client.get('first_name', '')} {client.get('last_name', '')}".strip(),
            "email": client.get("email", ""),
            "subdomain": client.get("subdomain", ""),
        },
        "project_alias": client.get("project_alias", "Project"),
    }


# ---------------------------------------------------------------------------
# Transform: /request-for-information/details  →  clean RFI detail
# ---------------------------------------------------------------------------

def transform_rfi_detail_response(raw: dict) -> dict:
    """Transform raw RFI detail response to clean agent-friendly format."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "RFI detail query failed"))

    data = raw["data"]

    # The rfi_list is keyed by string index "0"
    rfi_list = data.get("rfi_list", {})
    if isinstance(rfi_list, dict):
        rfi = rfi_list.get("0", rfi_list.get(0, {}))
    elif isinstance(rfi_list, list) and rfi_list:
        rfi = rfi_list[0]
    else:
        rfi = {}

    if not isinstance(rfi, dict):
        rfi = {}

    approvers_raw = data.get("rfi_approvers", [])
    replies_raw = data.get("rfi_approvers_replies", [])

    # Build reply lookup by approver_id
    reply_map: dict[int, list[dict]] = {}
    for r in replies_raw:
        if not isinstance(r, dict):
            continue
        aid = r.get("approver_id")
        if aid is None:
            continue
        if aid not in reply_map:
            reply_map[aid] = []
        reply_map[aid].append({
            "response": _strip_html(r.get("approver_response", "")),
            "type": RESPONSE_TYPE_MAP.get(r.get("response_type"), "Unknown"),
            "at": _parse_date(r.get("responded_at")),
        })

    # Build clean approver chain
    approvers: list[dict[str, Any]] = []
    for a in approvers_raw:
        if not isinstance(a, dict):
            continue
        approver_id = a.get("id")
        approvers.append({
            "approver_id": approver_id,
            "name": f"{a.get('first_name', '')} {a.get('last_name', '')}".strip(),
            "designation": a.get("designation", ""),
            "company": a.get("company_name", ""),
            "level": a.get("approver_level"),
            "status": "Responded" if a.get("status") == 1 else "Pending",
            "is_ball_in_court": bool(a.get("ball_in_court")),
            "assigned_at": _parse_date(a.get("assigned_at")),
            "replies": sorted(
                reply_map.get(approver_id, []),
                key=lambda x: x.get("at") or "",
            ),
        })

    # Extract distribution names only (strip sensitive data)
    distribution: list[dict[str, str]] = []
    dist_list = rfi_list.get("distributer_list", []) if isinstance(rfi_list, dict) else []
    if isinstance(dist_list, list):
        for d in dist_list:
            if not isinstance(d, dict):
                continue
            distribution.append({
                "name": f"{d.get('first_name', '')} {d.get('last_name', '')}".strip(),
                "company": d.get("company_name", ""),
            })

    # Extract company names from users list
    users_list = data.get("rfi_users_list", {})
    companies = list(users_list.keys()) if isinstance(users_list, dict) else []

    # Ball-in-court info
    bic_name = data.get("ball_in_court_user_name", "")
    bic_parts = bic_name.split(",") if bic_name else []

    return {
        "id": rfi.get("id"),
        "rfi_number": rfi.get("rfi_number", ""),
        "title": rfi.get("title", ""),
        "description": _strip_html(rfi.get("description", "")),
        "status": RFI_STATUS_MAP.get(rfi.get("rfi_status"), "Unknown"),
        "status_code": rfi.get("rfi_status"),
        "priority": PRIORITY_MAP.get(rfi.get("priority"), "Unknown"),
        "priority_code": rfi.get("priority"),
        "request_type": REQUEST_TYPE_MAP.get(rfi.get("request_type"), "Unknown"),
        "request_type_code": rfi.get("request_type"),
        "rfi_manager": {
            "name": rfi.get("rfi_manager_name", ""),
            "designation": rfi.get("rfi_manager_designation", ""),
            "company": rfi.get("rfi_manager_company", ""),
        },
        "responsible_company": rfi.get(
            "responsible_company_name", rfi.get("responsible_company", "")
        ),
        "location": rfi.get("location", ""),
        "drawing_number": rfi.get("drawing_number", ""),
        "due_date": _parse_date(rfi.get("due_date")),
        "due_date_display": rfi.get("due_date", ""),
        "stage": rfi.get("stage") if rfi.get("stage") != "NA" else None,
        "type": rfi.get("type") if rfi.get("type") != "NA" else None,
        "discipline": rfi.get("discipline") if rfi.get("discipline") != "NA" else None,
        "schedule_impact": IMPACT_MAP.get(rfi.get("schedule_impact"), "Unknown"),
        "cost_impact": IMPACT_MAP.get(rfi.get("cost_impact"), "Unknown"),
        "created_by": (rfi.get("created_name", "").split(",")[0].strip() or ""),
        "created_at": _parse_date(rfi.get("created_on")),
        "ball_in_court": {
            "user_name": bic_parts[0].strip() if bic_parts else "",
            "designation": " ".join(bic_parts[1:]).strip().strip("()") if len(bic_parts) > 1 else "",
            "company": "",
            "approver_id": data.get("ball_in_court_approver_id"),
        },
        "is_project_admin": data.get("is_project_admin", False),
        "approvers": approvers,
        "distribution": distribution,
        "official_response": data.get("official_response") or None,
        "companies_on_project": companies,
    }


# ---------------------------------------------------------------------------
# Transform: /request-for-information/getRfiList  →  clean RFI list
# ---------------------------------------------------------------------------

def _transform_rfi_list_item(rfi: dict) -> dict:
    """Transform a single RFI item from the list API to a clean format."""
    return {
        "id": rfi.get("id"),
        "rfi_number": rfi.get("rfi_number", ""),
        "title": rfi.get("title", ""),
        "description": _strip_html(rfi.get("description", "")),
        "status": RFI_LIST_STATUS_MAP.get(rfi.get("rfi_status"), "Unknown"),
        "status_code": rfi.get("rfi_status"),
        "priority": PRIORITY_MAP.get(rfi.get("priority"), "Unknown"),
        "request_type": REQUEST_TYPE_MAP.get(rfi.get("request_type"), "Unknown"),
        "responsible_company": rfi.get("responsible_company_name", rfi.get("responsible_company", "")),
        "location": rfi.get("location", ""),
        "drawing_number": rfi.get("drawing_number", ""),
        "due_date": _parse_date(rfi.get("due_date")),
        "schedule_impact": IMPACT_MAP.get(rfi.get("schedule_impact"), "Unknown"),
        "cost_impact": IMPACT_MAP.get(rfi.get("cost_impact"), "Unknown"),
        "cost": rfi.get("cost", 0),
        "created_by": rfi.get("created_name", ""),
        "created_on": _parse_date(rfi.get("created_on")),
        "rfi_manager_name": rfi.get("rfi_manager_name", ""),
        "ball_in_court": rfi.get("ball_in_court", ""),
        "over_due": rfi.get("over_due", False),
        "rfi_closed_date": _parse_date(str(rfi.get("rfi_closed_date", "")))
        if rfi.get("rfi_closed_date") and rfi.get("rfi_closed_date") != 0
        else None,
    }


def transform_rfi_list_response(raw: dict) -> dict:
    """Transform raw getRfiList response to clean agent-friendly format."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "RFI list query failed"))

    data = raw["data"]
    rfi_list_raw = data.get("rfi_list", [])

    rfi_list = [_transform_rfi_list_item(rfi) for rfi in rfi_list_raw if isinstance(rfi, dict)]

    return {
        "total_count": len(rfi_list),
        "rfi_list": rfi_list,
        "filter_status_options": data.get("filter_list_rfi_status", {}),
        "filter_responsible_companies": data.get("filter_list_responsible_company", {}),
        "filter_ball_in_court": data.get("filter_list_ball_in_court", {}),
    }
