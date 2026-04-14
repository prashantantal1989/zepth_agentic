"""Response transforms and request builders for Zepth Transmittal APIs."""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)

_STATUS_MAP = {0: "Draft", 1: "Published"}
_RECIPIENT_TYPE_MAP = {"1": "to", "2": "cc"}


def _strip_html(html: str, max_len: int = 200) -> str:
    """Remove HTML tags and truncate to max_len characters."""
    if not html:
        return ""
    clean = re.sub(r"<[^>]+>", "", html)
    clean = re.sub(r"\s+", " ", clean).strip()
    if len(clean) > max_len:
        return clean[:max_len] + "..."
    return clean


# ---------------------------------------------------------------------------
# Transform: /transmittal/index  →  flat schema + vocabulary
# ---------------------------------------------------------------------------

def transform_transmittal_index(raw: dict) -> dict:
    """Convert index response into clean schema with stripped user data."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Transmittal index query failed"))

    data = raw["data"]

    # Project context
    project = {
        "id": data.get("project_id"),
        "name": data.get("project_name", ""),
        "code": data.get("project_code", ""),
        "currency": data.get("project_currency", ""),
        "logo_url": data.get("project_logo", ""),
    }

    # User context
    user_context = {
        "user_id": data.get("user_id"),
        "is_project_owner": bool(data.get("is_project_owner", 0)),
        "role": data.get("role", ""),
    }

    # Companies — strip to essentials
    companies: list[dict[str, Any]] = []
    for c in data.get("companies", []):
        if not isinstance(c, dict):
            continue
        cid = c.get("id")
        if cid is None:
            continue
        companies.append({
            "id": cid,
            "name": c.get("name", c.get("company_name", "")),
        })

    # Users — strip sensitive fields aggressively
    users: list[dict[str, Any]] = []
    for u in data.get("transmittal_users", []):
        if not isinstance(u, dict):
            continue
        uid = u.get("id", u.get("user_id"))
        if uid is None:
            continue
        first = u.get("first_name", "")
        last = u.get("last_name", "")
        name = f"{first} {last}".strip() if first or last else u.get("name", "")
        users.append({
            "user_id": uid,
            "name": name,
            "email": u.get("email", ""),
            "company_id": u.get("company_id", ""),
            "company_name": u.get("company_name", ""),
            "designation": u.get("designation", ""),
        })

    # Purpose of issue
    purposes: list[dict[str, Any]] = []
    for p in data.get("purpose_of_issue", []):
        if not isinstance(p, dict):
            continue
        pid = p.get("id")
        if pid is None:
            continue
        purposes.append({
            "id": pid,
            "label": p.get("label", p.get("name", p.get("option_value", ""))),
        })

    return {
        "project": project,
        "user_context": user_context,
        "companies": companies,
        "users": users,
        "purpose_of_issue": purposes,
    }


# ---------------------------------------------------------------------------
# Transform: /transmittal/getTransmittalByTab  →  clean transmittal list
# ---------------------------------------------------------------------------

def transform_transmittal_list(raw: dict) -> dict:
    """Convert transmittal list response into clean paginated list."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Transmittal list query failed"))

    data = raw["data"]

    # Handle nested data structure
    if isinstance(data, dict):
        records = data.get("data", [])
        records_total = data.get("recordsTotal", 0)
        records_filtered = data.get("recordsFiltered", 0)
        total_count = data.get("total_count", records_total)
        total_draft_count = data.get("total_draft_count", 0)
    else:
        records = data if isinstance(data, list) else []
        records_total = raw.get("recordsTotal", len(records))
        records_filtered = raw.get("recordsFiltered", records_total)
        total_count = raw.get("total_count", records_total)
        total_draft_count = raw.get("total_draft_count", 0)

    transmittals: list[dict[str, Any]] = []
    for item in records:
        if not isinstance(item, dict):
            continue
        transmittals.append({
            "id": item.get("tid", item.get("id")),
            "reference_no": item.get("reference_no", ""),
            "subject": item.get("subject", ""),
            "purpose": item.get("purpose_value", ""),
            "purpose_id": item.get("purpose_of_issue"),
            "status": _STATUS_MAP.get(item.get("transmittal_status", 0), "Unknown"),
            "is_confidential": bool(item.get("is_confidential", 0)),
            "notification_sent": bool(item.get("is_notify", 0)),
            "sender": {
                "user_id": item.get("created_by"),
                "name": item.get("created_by_name", ""),
                "company": item.get("created_by_company", ""),
            },
            "message_preview": _strip_html(item.get("message", "")),
            "docs_count": item.get("docs_count", 0),
            "created_at": item.get("created_at", ""),
            "modified_at": item.get("updated_at", item.get("modified_at", "")),
        })

    return {
        "transmittals": transmittals,
        "pagination": {
            "total": records_total,
            "filtered": records_filtered,
            "total_with_drafts": total_count,
            "draft_count": total_draft_count,
        },
    }


# ---------------------------------------------------------------------------
# Transform: /transmittal/view  →  transmittal detail with documents
# ---------------------------------------------------------------------------

def transform_transmittal_view(raw: dict) -> dict:
    """Extract transmittal detail, documents by discipline, and acknowledgements."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Transmittal view query failed"))

    data = raw["data"]
    item = data.get("transmittal", {})
    if isinstance(item, list):
        item = item[0] if item else {}

    transmittal = {
        "id": item.get("id", item.get("tid")),
        "reference_no": item.get("reference_no", ""),
        "subject": item.get("subject", ""),
        "purpose": item.get("purpose_value", ""),
        "purpose_id": item.get("purpose_of_issue"),
        "status": _STATUS_MAP.get(item.get("transmittal_status", 0), "Unknown"),
        "is_confidential": bool(item.get("is_confidential", 0)),
        "notification_sent": bool(item.get("is_notify", 0)),
        "sender": {
            "user_id": item.get("created_by"),
            "name": item.get("created_by_name", ""),
            "company": item.get("created_by_company", ""),
        },
        "message_plain": _strip_html(item.get("message", ""), max_len=2000),
        "created_at": item.get("created_at", ""),
        "modified_at": item.get("updated_at", item.get("modified_at", "")),
    }

    # Documents grouped by discipline
    raw_docs = data.get("transmittal_docs", {})
    by_discipline: dict[str, list[dict]] = {}
    total_doc_count = 0

    if isinstance(raw_docs, dict):
        for discipline, doc_list in raw_docs.items():
            if not isinstance(doc_list, list):
                continue
            clean_docs = []
            for raw_d in doc_list:
                if not isinstance(raw_d, dict):
                    continue
                # API wraps each doc as {"info": {...}}; unwrap if present
                d = raw_d.get("info", raw_d) if isinstance(raw_d.get("info"), dict) else raw_d
                clean_docs.append({
                    "doc_id": d.get("id"),
                    "document_no": d.get("document_no", ""),
                    "title": d.get("document_title", ""),
                    "type": d.get("doc_type", ""),
                    "revision": d.get("revision", ""),
                    "version": d.get("version", 1),
                    "status": d.get("status_value", ""),
                    "is_current": bool(d.get("is_current", 1)),
                    "is_confidential": bool(d.get("is_confidential", 0)),
                    "company": d.get("company_name", ""),
                    "created_by": d.get("created_name", ""),
                    "extension": d.get("doc_extension", ""),
                    "size": d.get("doc_size", ""),
                    "doc_url": d.get("doc_url", ""),
                    "file_name": d.get("doc_name", ""),
                })
                total_doc_count += 1
            if clean_docs:
                by_discipline[discipline] = clean_docs

    documents = {
        "total_count": data.get("docs_count", total_doc_count),
        "total_size": data.get("total_docs_size", ""),
        "restricted_count": data.get("doc_no_access_count", 0),
        "by_discipline": by_discipline,
    }

    # Acknowledgements
    acknowledgements = data.get("acknowledgement_history", [])

    return {
        "transmittal": transmittal,
        "documents": documents,
        "acknowledgements": acknowledgements,
    }


# ---------------------------------------------------------------------------
# Transform: /transmittal/getSentEmailHistory  →  send events + recipients
# ---------------------------------------------------------------------------

def transform_email_history(raw: dict, transmittal_id: int | None = None) -> dict:
    """Flatten timestamped send events into structured recipient list."""
    # The response may be the raw data dict directly (keyed by timestamp)
    # or wrapped in {"status": "success", "data": {...}}
    if isinstance(raw, dict) and "data" in raw:
        events_data = raw["data"]
    else:
        events_data = raw

    send_events: list[dict[str, Any]] = []
    all_recipient_ids: set[str] = set()
    all_companies: set[str] = set()
    first_sent = None
    last_sent = None

    for timestamp_key, event in events_data.items():
        if not isinstance(event, dict):
            continue

        sent_by = event.get("created_by", "")
        recipients: list[dict[str, Any]] = []

        to_groups = event.get("to", {})
        if isinstance(to_groups, dict):
            for group_key, group_recipients in to_groups.items():
                if not isinstance(group_recipients, list):
                    continue
                # Parse company and role from group key "Company - Role"
                parts = group_key.rsplit(" - ", 1)
                company = parts[0].strip() if parts else group_key
                company_role = parts[1].strip() if len(parts) > 1 else ""

                for r in group_recipients:
                    if not isinstance(r, dict):
                        continue
                    uid = str(r.get("user_id", ""))
                    recipients.append({
                        "user_id": uid,
                        "name": r.get("fullname", ""),
                        "email": r.get("email_id", ""),
                        "designation": r.get("user_designation", ""),
                        "company": company,
                        "company_role": company_role,
                        "type": _RECIPIENT_TYPE_MAP.get(
                            str(r.get("recipient_type", "1")), "to"
                        ),
                        "sent_status": "delivered" if r.get("sent_status") == 1 else "failed",
                        "is_external": bool(r.get("is_external_user", 0)),
                    })
                    all_recipient_ids.add(uid)
                    all_companies.add(company)

        # Parse the timestamp
        sent_at = timestamp_key
        try:
            dt = datetime.strptime(timestamp_key, "%m-%d-%Y %H:%M:%S")
            sent_at = dt.strftime("%Y-%m-%d %H:%M:%S")
            if first_sent is None or dt < first_sent:
                first_sent = dt
            if last_sent is None or dt > last_sent:
                last_sent = dt
        except (ValueError, TypeError):
            pass

        send_events.append({
            "sent_at": sent_at,
            "sent_by": sent_by,
            "recipients": recipients,
        })

    return {
        "transmittal_id": transmittal_id,
        "send_events": send_events,
        "summary": {
            "total_recipients": len(all_recipient_ids),
            "total_send_events": len(send_events),
            "companies_reached": sorted(all_companies),
            "first_sent": first_sent.strftime("%Y-%m-%d %H:%M:%S") if first_sent else None,
            "last_sent": last_sent.strftime("%Y-%m-%d %H:%M:%S") if last_sent else None,
        },
    }


# ---------------------------------------------------------------------------
# Transform: /transmittal/transmittalDraftList  →  draft list
# ---------------------------------------------------------------------------

def transform_draft_list(raw: dict) -> dict:
    """Extract draft transmittals for stale draft analysis."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Draft list query failed"))

    drafts: list[dict[str, Any]] = []
    for d in raw["data"]:
        if not isinstance(d, dict):
            continue
        drafts.append({
            "id": d.get("id"),
            "reference_no": d.get("reference_no"),
            "subject": d.get("subject"),
            "purpose_of_issue": d.get("purpose_of_issue"),
            "created_at": d.get("created_at", ""),
            "all_to_emails": d.get("all_to_emails", ""),
            "all_cc_emails": d.get("all_cc_emails", ""),
        })

    return {
        "total": len(drafts),
        "drafts": drafts,
    }


# ---------------------------------------------------------------------------
# Request builder for getTransmittalByTab
# ---------------------------------------------------------------------------

def build_transmittal_list_request(
    project_id: int,
    user_id: int,
    token: str,
    *,
    tab_type: str = "all",
    search: str | None = None,
    ref_filter: str | None = None,
    subject_filter: str | None = None,
    daterange: str | None = None,
    from_filter: str | None = None,
    to_filter: str | None = None,
    from_company_filter: str | None = None,
    to_company_filter: str | None = None,
    purpose_of_issue_filter: str | None = None,
    start: int = 0,
    length: int = 100,
) -> dict:
    """Build the request body for getTransmittalByTab."""
    return {
        "project_id": project_id,
        "user_id": str(user_id),
        "type": tab_type,
        "allFilter": search or "",
        "ref_filter": ref_filter or "",
        "subject_filter": subject_filter or "",
        "daterange": daterange or "",
        "from_filter": from_filter or "",
        "to_filter": to_filter or "",
        "from_company_filter": from_company_filter or "",
        "to_company_filter": to_company_filter or "",
        "purpose_of_issue_filter": purpose_of_issue_filter or "",
        "start": start,
        "length": length,
        "draw": 0,
        "token": token,
    }
