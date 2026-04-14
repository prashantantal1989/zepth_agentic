"""Response transforms and request builders for Zepth Document Register APIs."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Transform: /document-register/index  →  flat schema
# ---------------------------------------------------------------------------

def transform_index_response(raw: dict) -> dict:
    """Convert the deeply nested index response into a flat filter vocabulary."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Index query failed"))

    data = raw["data"]

    # Extract filter lists from project_input_elements
    filters: dict[str, list] = {"types": [], "stages": [], "disciplines": [], "statuses": []}

    label_map = {
        "Type": "types",
        "Stage": "stages",
        "Discipline": "disciplines",
        "Status": "statuses",
    }

    for element in data.get("project_input_elements", []):
        # Skip non-dict entries (API may include strings or other types)
        if not isinstance(element, dict):
            continue
        label = element.get("label", "")
        target_key = label_map.get(label)
        if target_key is None:
            continue
        for opt in element.get("list_option", []):
            if not isinstance(opt, dict):
                continue
            opt_id = opt.get("id")
            if opt_id is None:
                continue
            entry: dict[str, Any] = {"id": opt_id, "name": opt.get("option_value", opt.get("name", ""))}
            code = opt.get("code") or opt.get("option_code")
            if code:
                entry["code"] = code
            # Status alias (e.g. "A - Approved")
            alias = opt.get("alias")
            if alias:
                entry["alias"] = alias
            filters[target_key].append(entry)

    return {
        "project_id": data.get("project_id", raw.get("project_id")),
        "project_name": data.get("project_name", ""),
        "project_code": data.get("project_code", ""),
        "total_documents": (data.get("document_register_list_count") or {}).get("count", 0),
        "temp_documents": (data.get("document_register_list_count") or {}).get("temp_count", 0),
        "filters": filters,
    }


# ---------------------------------------------------------------------------
# Transform: /document-register/filterDocs  →  clean document list
# ---------------------------------------------------------------------------

def transform_filter_response(raw: dict) -> dict:
    """Strip bloat from filterDocs response. Extract agent-relevant fields."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Filter query failed"))

    documents = []
    for doc in raw["data"]:
        documents.append({
            "id": doc["id"],
            "doc_no": doc.get("document_no", ""),
            "title": doc.get("document_title", ""),
            "file_name": doc.get("doc_name", ""),
            "doc_url": doc.get("doc_url", ""),
            "revision": doc.get("revision", ""),
            "version": doc.get("version", 1),
            "is_current": bool(doc.get("is_current", 1)),
            "type": doc.get("doc_type"),
            "discipline": doc.get("discipline"),
            "stage": doc.get("status", ""),           # raw "status" = stage
            "status": doc.get("dc_status_value", doc.get("status_value", "")),  # review status
            "is_confidential": bool(doc.get("is_confidential", 0)),
            "added_by": doc.get("created_name", ""),
            "added_by_id": doc.get("created_by", doc.get("created_user_id")),
            "created_date": doc.get("created_date", ""),
            "created_at": doc.get("created_at", ""),
            "file_ext": doc.get("doc_extension", ""),
            "file_size": doc.get("doc_size", ""),
        })

    return {
        "total": raw.get("document_count", len(documents)),
        "page": raw.get("current_page", 1),
        "total_pages": raw.get("total_page_number", 1),
        "per_page": raw.get("per_page", 50),
        "documents": documents,
    }


# ---------------------------------------------------------------------------
# Request builder for filterDocs
# ---------------------------------------------------------------------------

def _resolve_ids(value: str | None, options: list[dict]) -> list[int]:
    """Match a human-readable filter value to numeric IDs.

    Matches against name, code, or alias (case-insensitive).
    Accepts comma-separated values for OR-combined filters.
    """
    if not value:
        return []

    ids: list[int] = []
    for term in [v.strip() for v in value.split(",")]:
        term_lower = term.lower()
        for opt in options:
            if (
                term_lower == opt.get("name", "").lower()
                or term_lower == opt.get("code", "").lower()
                or term_lower == opt.get("alias", "").lower()
            ):
                ids.append(opt["id"])
                break
    return ids


# ---------------------------------------------------------------------------
# Transform: /document-register/getcompanyusers  →  flat user list
# ---------------------------------------------------------------------------

def transform_company_users(raw: dict) -> dict:
    """Convert getcompanyusers response into a clean user list."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Company users query failed"))

    users = []
    for item in raw["data"].get("suggestions", []):
        tag = item.get("tag", "")
        value = item.get("value", "")
        tag_name = item.get("tag_name", "")

        # tag format: "FirstName LastName (email)" — extract name
        name = tag.split("(")[0].strip() if "(" in tag else tag.strip()

        # value format: "user_id-company_id"
        parts = str(value).split("-", 1)
        user_id = parts[0] if parts else value
        company_id = parts[1] if len(parts) > 1 else ""

        users.append({
            "name": name,
            "email": tag_name,
            "user_id": user_id,
            "company_id": company_id,
        })

    return {"users": users}


# ---------------------------------------------------------------------------
# Transform: /document-register/auditLogs  →  flat audit data
# ---------------------------------------------------------------------------

def transform_audit_logs(raw: dict) -> dict:
    """Flatten auditLogs response into 6 structured datasets."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Audit logs query failed"))

    data = raw["data"]

    # Basic identification
    document_id = data.get("id", data.get("document_id"))
    project_name = data.get("project_name", "")

    # Version history
    versions = []
    for v in data.get("previous_versions", []):
        versions.append({
            "version": v.get("version"),
            "revision": v.get("revision"),
            "status": v.get("status_value", v.get("dc_status_value", "")),
            "created_by": v.get("created_name", ""),
            "created_at": v.get("created_at", ""),
        })

    # Transmittal counts
    sent_list = data.get("transmittal_history", {}).get("transmittal_sent", [])
    recv_list = data.get("transmittal_history", {}).get("transmittal_received", [])
    transmittals_sent = len(sent_list) if isinstance(sent_list, list) else 0
    transmittals_received = len(recv_list) if isinstance(recv_list, list) else 0
    transmittal_gap = transmittals_sent - transmittals_received

    # Transmittal sent details
    transmittal_details = []
    if isinstance(sent_list, list):
        for t in sent_list:
            transmittal_details.append({
                "to": t.get("to_user_name", ""),
                "company": t.get("to_company_name", ""),
                "from": t.get("from_user_name", ""),
                "ref": t.get("transmittal_ref", t.get("reference", "")),
                "date": t.get("created_at", t.get("sent_date", "")),
            })

    # Related items
    related_items = data.get("related_items", [])
    submittal_related_items = data.get("submittal_related_items", [])

    # Audit log entries
    audit_entries = []
    for entry in data.get("audit_log", []):
        audit_entries.append({
            "action": entry.get("action", ""),
            "module": entry.get("module", ""),
            "by": entry.get("created_name", entry.get("user_name", "")),
            "company": entry.get("company_name", ""),
            "at": entry.get("created_at", ""),
            "revision": entry.get("revision", ""),
            "transmittal_ref": entry.get("transmittal_ref", ""),
        })

    return {
        "document_id": document_id,
        "project_name": project_name,
        "version_history": versions,
        "transmittals_sent": transmittals_sent,
        "transmittals_received": transmittals_received,
        "transmittal_gap": transmittal_gap,
        "transmittal_details": transmittal_details,
        "related_items": related_items,
        "submittal_related_items": submittal_related_items,
        "audit_log": audit_entries,
    }


# ---------------------------------------------------------------------------
# Transform: /document-register/getProjectDocumentRegisterList  →  flat list
# ---------------------------------------------------------------------------

def transform_register_list(raw: dict) -> dict:
    """Convert getProjectDocumentRegisterList response into a clean doc list."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Register list query failed"))

    documents = []
    for doc in raw["data"]:
        documents.append({
            "id": doc.get("id"),
            "doc_no": doc.get("document_no", ""),
            "title": doc.get("document_title", ""),
            "version": doc.get("version", 1),
            "revision": doc.get("revision", ""),
            "is_current": bool(doc.get("is_current", 1)),
            "is_confidential": bool(doc.get("is_confidential", 0)),
            "is_locked": bool(doc.get("is_locked", 0)),
            "status": doc.get("dc_status_value", doc.get("status_value", "")),
            "stage": doc.get("status", ""),
            "doc_type": doc.get("doc_type", ""),
            "discipline": doc.get("discipline", ""),
            "created_by": doc.get("created_name", ""),
            "company_id": doc.get("company_id", ""),
            "created_at": doc.get("created_at", ""),
            "extension": doc.get("doc_extension", ""),
            "size": doc.get("doc_size", ""),
            "parent_id": doc.get("parent_id"),
            "has_custom_fields": bool(doc.get("has_custom_fields", 0)),
            "has_bim": bool(doc.get("has_bim", 0)),
        })

    return {
        "total_documents": raw.get("document_count", len(documents)),
        "page": raw.get("current_page", 1),
        "total_pages": raw.get("total_page_number", 1),
        "documents": documents,
    }


# ---------------------------------------------------------------------------
# Request builder for filterDocs
# ---------------------------------------------------------------------------

def build_filter_request(
    project_id: int,
    user_id: int,
    token: str,
    schema_cache: dict,
    *,
    status: str | None = None,
    discipline: str | None = None,
    doc_type: str | None = None,
    stage: str | None = None,
    search: str | None = None,
    page: int = 1,
    limit: int = 50,
    include_previous: bool = False,
    date_from: str | None = None,
    date_to: str | None = None,
    created_by_user_id: int | None = None,
) -> dict:
    """Build the raw API request body from agent-friendly parameters."""

    filters = schema_cache.get("filters", {})
    type_ids = _resolve_ids(doc_type, filters.get("types", []))
    disc_ids = _resolve_ids(discipline, filters.get("disciplines", []))
    status_ids = _resolve_ids(status, filters.get("statuses", []))
    stage_ids = _resolve_ids(stage, filters.get("stages", []))

    body: dict[str, Any] = {
        "project_id": project_id,
        "user_id": str(user_id),
        "page": page,
        "length": limit,
        "sort_column_idx": None,
        "sort_by": "desc",
        "filter_type": "register",
        "get_previous_check": 1 if include_previous else 0,
        "token": token,
    }

    # Only include filter fields when non-empty — API errors on empty strings/arrays
    if search:
        body["advanced_search_text"] = search
    if type_ids:
        body["type"] = type_ids
    if disc_ids:
        body["discipline"] = disc_ids
    if status_ids:
        body["status"] = status_ids
    if stage_ids:
        body["stage"] = stage_ids

    if date_from is not None:
        body["date_from"] = date_from
    if date_to is not None:
        body["date_to"] = date_to
    if created_by_user_id is not None:
        body["created_by_user_id"] = created_by_user_id

    return body


def build_count_request(
    project_id: int,
    user_id: int,
    token: str,
    schema_cache: dict,
    *,
    status: str | None = None,
    discipline: str | None = None,
    doc_type: str | None = None,
    stage: str | None = None,
) -> dict:
    """Build a minimal filterDocs request body that returns only ``document_count``.

    Sets ``length=1`` and ``page=1`` so the API transfers almost no document
    data — we only need the server-side ``document_count`` field.
    """
    return build_filter_request(
        project_id=project_id,
        user_id=user_id,
        token=token,
        schema_cache=schema_cache,
        status=status,
        discipline=discipline,
        doc_type=doc_type,
        stage=stage,
        page=1,
        limit=1,
    )
