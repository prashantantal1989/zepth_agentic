"""Response transforms for Zepth Correspondence (Mail) APIs.

Strips bloat, sensitive fields, and HTML from raw API responses
to produce clean, token-efficient dicts for the LLM.
"""

from __future__ import annotations

import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Status / code mappings
# ---------------------------------------------------------------------------

COR_STATUS_MAP = {1: "Open", 2: "Closed"}
ASSIGNED_STATUS_MAP = {0: "No Action Needed", 1: "Pending", 2: "Response Received", 3: "Unknown"}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _strip_html(html_str: str | None) -> str:
    """Remove HTML tags and collapse whitespace."""
    if not html_str:
        return ""
    clean = re.sub(r"<[^>]+>", " ", html_str)
    return re.sub(r"\s+", " ", clean).strip()


def _extract_recipients(raw_list: list) -> list[dict]:
    """Extract safe recipient details from toAll/ccAll arrays."""
    recipients = []
    for u in raw_list:
        if not isinstance(u, dict):
            continue
        name = f"{u.get('first_name', '')} {u.get('last_name', '')}".strip()
        recipients.append({
            "id": u.get("id"),
            "name": name,
            "company": u.get("company_name", ""),
            "designation": u.get("designation"),
        })
    return recipients


# ---------------------------------------------------------------------------
# Transform: /correspondence/index  →  project context + vocabulary
# ---------------------------------------------------------------------------


def transform_index_response(raw: dict) -> dict:
    """Strip sensitive user data, extract agent-relevant fields only.

    Security: Removes password hashes, tokens, emails, phone numbers from
    get_transmittal_users_new / get_corr_users. Only keeps id, name, company.
    """
    data = raw.get("data", raw)

    # Correspondence type vocabulary
    corr_types = []
    for t in data.get("corr_type", []):
        if isinstance(t, dict):
            corr_types.append({
                "id": t.get("id"),
                "name": t.get("cor_type", ""),
                "code": t.get("code", ""),
            })

    # Company directory (safe fields only)
    companies = []
    for c in data.get("company_by_project_id", []):
        if isinstance(c, dict):
            companies.append({"id": c.get("id"), "name": c.get("name", "")})

    # User directory grouped by company (strip sensitive fields)
    users: dict[str, list[dict]] = {}
    raw_users = data.get("get_corr_users", {})
    if isinstance(raw_users, dict):
        for company_name, user_list in raw_users.items():
            if not isinstance(user_list, list):
                continue
            users[company_name] = [
                {
                    "id": u.get("id"),
                    "name": f"{u.get('first_name', '')} {u.get('last_name', '')}".strip(),
                    "designation": u.get("designation", ""),
                }
                for u in user_list
                if isinstance(u, dict)
            ]

    # Client details
    client = {}
    client_list = data.get("client_details", [])
    if isinstance(client_list, list) and client_list:
        c = client_list[0] if isinstance(client_list[0], dict) else {}
        client = {
            "company_name": c.get("company_name", ""),
            "project_currency": c.get("project_currency", ""),
        }

    return {
        "project": {
            "id": data.get("project_id"),
            "name": data.get("project_name", ""),
            "code": data.get("project_code", ""),
        },
        "correspondence_types": corr_types,
        "companies": companies,
        "users": users,
        "client": client,
        "user_role": data.get("check_role_correspondence"),
    }


# ---------------------------------------------------------------------------
# Transform: /correspondence/getCorrespondenceByTab  →  clean list
# ---------------------------------------------------------------------------


def transform_list_response(raw: dict) -> dict:
    """Transform paginated correspondence list to clean format."""
    raw_items = raw.get("data", [])
    if not isinstance(raw_items, list):
        raw_items = []

    items = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        items.append({
            "id": item.get("id"),
            "ref": item.get("cor_number", ""),
            "type": item.get("cor_type", ""),
            "status": COR_STATUS_MAP.get(item.get("cor_status"), str(item.get("cor_status", ""))),
            "assigned_status": ASSIGNED_STATUS_MAP.get(
                item.get("assigned_status"), str(item.get("assigned_status", "")),
            ),
            "subject": item.get("subject", ""),
            "message": _strip_html(item.get("message", ""))[:200],
            "is_private": bool(item.get("is_private")),
            "is_response": bool(item.get("is_response")),
            "is_overdue": item.get("is_overdue") == "true",
            "due_date": item.get("due_date"),
            "sent_on": item.get("sent_on", ""),
            "sender": item.get("created_by_name", ""),
            "sender_id": item.get("created_by"),
            "thread_id": item.get("thread_id"),
            "thread_count": item.get("count_of_thread", 0),
            "reply_to_id": item.get("reply_to_id"),
            "is_main_thread": bool(item.get("is_main_tread")),
        })

    return {
        "items": items,
        "total": raw.get("recordsTotal", len(items)),
        "filtered": raw.get("recordsFiltered", len(items)),
    }


# ---------------------------------------------------------------------------
# Transform: /correspondence/view  →  single detail
# ---------------------------------------------------------------------------


def transform_view_response(raw: dict) -> dict:
    """Transform single correspondence detail view."""
    data = raw.get("data", {})
    if not isinstance(data, dict):
        data = {}

    cor = data.get("correspondence", {})
    if not isinstance(cor, dict):
        cor = {}

    # Thread records (enriched with subject, dates, status, hierarchy)
    thread_records = []
    for tr in data.get("corr_thread_record", []):
        if not isinstance(tr, dict):
            continue
        thread_records.append({
            "id": tr.get("id"),
            "ref": tr.get("label", tr.get("cor_number", "")),
            "sender": tr.get("user_name", ""),
            "type": "original" if tr.get("type") == 1 else "reply",
            "subject": tr.get("subject", ""),
            "message": _strip_html(tr.get("message", ""))[:200],
            "sent_on": tr.get("sent_on", ""),
            "due_date": tr.get("due_date"),
            "reply_to_id": tr.get("reply_to_id"),
            "cor_status": COR_STATUS_MAP.get(tr.get("cor_status"), str(tr.get("cor_status", ""))),
            "assigned_status": ASSIGNED_STATUS_MAP.get(
                tr.get("assigned_status"), str(tr.get("assigned_status", "")),
            ),
            "corr_type": tr.get("cor_type", ""),
        })

    return {
        "id": cor.get("id"),
        "ref": cor.get("cor_number", ""),
        "type_id": cor.get("cor_type"),
        "type_name": cor.get("corr_type", ""),
        "subject": cor.get("subject", ""),
        "message": _strip_html(cor.get("message", "")),
        "status": COR_STATUS_MAP.get(cor.get("cor_status"), str(cor.get("cor_status", ""))),
        "assigned_status": ASSIGNED_STATUS_MAP.get(
            cor.get("assigned_status"), str(cor.get("assigned_status", "")),
        ),
        "is_response": bool(cor.get("is_response")),
        "due_date": cor.get("due_date"),
        "thread_id": cor.get("thread_id"),
        "reply_to_id": cor.get("reply_to_id"),
        "sent_on": cor.get("sent_on", ""),
        "created_by": cor.get("created_by"),
        "response_count": cor.get("response_count", 0),
        "thread_records": thread_records,
    }


# ---------------------------------------------------------------------------
# Transform: /correspondence/getAllCorrByThreadId  →  full thread
# ---------------------------------------------------------------------------


def _transform_thread_item(item: dict) -> dict:
    """Transform a single thread item (original or reply)."""
    # Attached documents
    docs = []
    for d in item.get("correspondenceDocs", []):
        if not isinstance(d, dict):
            continue
        docs.append({
            "doc_no": d.get("document_no", "-"),
            "title": d.get("document_title", d.get("doc_name", "")),
            "doc_name": d.get("doc_name", ""),
            "extension": d.get("doc_extension", ""),
            "size": d.get("size", d.get("doc_size", "")),
            "version": d.get("version"),
            "revision": d.get("revision", ""),
        })

    # Rich recipient details from toAll/ccAll arrays
    to_details = _extract_recipients(item.get("toAll", []))
    cc_details = _extract_recipients(item.get("ccAll", []))

    # Correspondence type name
    corr_type_obj = item.get("corr_type")
    if isinstance(corr_type_obj, dict):
        corr_type = corr_type_obj.get("cor_type", "")
    elif isinstance(corr_type_obj, str):
        corr_type = corr_type_obj
    else:
        corr_type = ""

    return {
        "id": item.get("id"),
        "ref": item.get("cor_number", ""),
        "subject": item.get("subject", ""),
        "message": _strip_html(item.get("message", ""))[:500],
        "sender": item.get("created_by_name", ""),
        "sent_on": item.get("sent_on", ""),
        "created_at": item.get("created_at", ""),
        "to": item.get("all_to_emails", []),
        "cc": item.get("all_cc_emails", []),
        "to_details": to_details,
        "cc_details": cc_details,
        "corr_type": corr_type,
        "is_response": bool(item.get("is_response")),
        "is_private": bool(item.get("is_private")),
        "assigned_status": ASSIGNED_STATUS_MAP.get(
            item.get("assigned_status"), str(item.get("assigned_status", "")),
        ),
        "reply_to_id": item.get("reply_to_id"),
        "due_date": item.get("due_date"),
        "cor_status": COR_STATUS_MAP.get(item.get("cor_status"), str(item.get("cor_status", ""))),
        "docs_count": len(docs),
        "docs": docs,
    }


def transform_thread_response(raw: dict) -> dict:
    """Transform full thread response.

    The API splits thread items across two fields (data / reply_data).
    We merge them into a single ``items`` list so the LLM sees every
    correspondence item — with recipients and attached documents — in
    one flat array.  Each item already carries ``is_response`` and
    ``reply_to_id`` so the agent can reconstruct the hierarchy.
    """
    main_items = raw.get("data", [])
    reply_items = raw.get("reply_data", [])

    if not isinstance(main_items, list):
        main_items = []
    if not isinstance(reply_items, list):
        reply_items = []

    items = [_transform_thread_item(i) for i in main_items if isinstance(i, dict)]
    items.extend([_transform_thread_item(i) for i in reply_items if isinstance(i, dict)])

    return {
        "items": items,
        "response_count": raw.get("responseCount", 0),
        "total_docs": raw.get("total_docs", 0),
    }


# ---------------------------------------------------------------------------
# Transform: /correspondence/getCorDocs  →  document register metadata
# ---------------------------------------------------------------------------


def transform_docs_response(raw: dict) -> dict:
    """Transform correspondence documents response to clean format."""
    data = raw.get("data", [])
    if not isinstance(data, list):
        data = []

    docs: list[dict[str, Any]] = []
    for d in data:
        if not isinstance(d, dict):
            continue
        docs.append({
            "id": d.get("id"),
            "document_no": d.get("document_no", ""),
            "document_title": d.get("document_title", ""),
            "doc_name": d.get("doc_name", ""),
            "doc_extension": d.get("doc_extension", ""),
            "doc_size": d.get("doc_size", ""),
            "version": d.get("version"),
            "revision": d.get("revision", ""),
            "review_status": d.get("dc_status_value_id", ""),
            "stage": d.get("status") or d.get("status_value", ""),
            "doc_type": d.get("doc_type", ""),
            "discipline": d.get("discipline", ""),
            "is_confidential": bool(d.get("is_confidential")),
            "is_current": bool(d.get("is_current")),
            "uploaded_by": d.get("created_name", ""),
            "company": d.get("company_name", ""),
            "created_date": d.get("created_date", ""),
            "modified_at": d.get("modified_at", ""),
        })

    return {
        "total": len(docs),
        "documents": docs,
    }
