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
            "revision": doc.get("revision", ""),
            "version": doc.get("version", 1),
            "is_current": bool(doc.get("is_current", 1)),
            "type": doc.get("doc_type"),
            "discipline": doc.get("discipline"),
            "stage": doc.get("status", ""),           # raw "status" = stage
            "status": doc.get("dc_status_value", doc.get("status_value", "")),  # review status
            "is_confidential": bool(doc.get("is_confidential", 0)),
            "added_by": doc.get("created_name", ""),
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
) -> dict:
    """Build the raw API request body from agent-friendly parameters."""

    filters = schema_cache.get("filters", {})
    type_ids = _resolve_ids(doc_type, filters.get("types", []))
    disc_ids = _resolve_ids(discipline, filters.get("disciplines", []))
    status_ids = _resolve_ids(status, filters.get("statuses", []))
    stage_ids = _resolve_ids(stage, filters.get("stages", []))

    return {
        "project_id": project_id,
        "user_id": str(user_id),
        "page": page,
        "length": limit,
        "sort_column_idx": None,
        "sort_by": "desc",
        "filter_type": "",
        "advanced_search_text": search or "",
        "document_no": "",
        "name": "",
        "revision": "",
        "type": type_ids,
        "discipline": disc_ids,
        "status": status_ids,
        "stage": stage_ids,
        "get_previous_check": 1 if include_previous else 0,
        "token": token,
    }
