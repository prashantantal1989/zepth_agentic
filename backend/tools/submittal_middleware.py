"""Response transforms and request builders for Zepth Submittal APIs."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Transform: /submittal/index  →  flat schema
# ---------------------------------------------------------------------------

def transform_submittal_index_response(raw: dict) -> dict:
    """Convert the nested submittal index response into a flat filter vocabulary."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Submittal index query failed"))

    data = raw["data"]

    types: list[dict[str, Any]] = []
    statuses: list[dict[str, Any]] = []
    responsible_companies: list[dict[str, Any]] = []

    # Extract submittal types
    for t in data.get("submittal_type", data.get("types", [])):
        if not isinstance(t, dict):
            continue
        tid = t.get("id")
        if tid is None:
            continue
        types.append({
            "id": tid,
            "name": t.get("name", t.get("option_value", "")),
        })

    # Extract statuses
    for s in data.get("submittal_status", data.get("statuses", [])):
        if not isinstance(s, dict):
            continue
        sid = s.get("id")
        if sid is None:
            continue
        entry: dict[str, Any] = {
            "id": sid,
            "name": s.get("name", s.get("option_value", "")),
        }
        alias = s.get("alias")
        if alias:
            entry["alias"] = alias
        statuses.append(entry)

    # Extract responsible companies
    for c in data.get("responsible_company", data.get("companies", [])):
        if not isinstance(c, dict):
            continue
        cid = c.get("id")
        if cid is None:
            continue
        responsible_companies.append({
            "id": cid,
            "name": c.get("name", c.get("company_name", "")),
        })

    return {
        "project_id": data.get("project_id", raw.get("project_id")),
        "types": types,
        "statuses": statuses,
        "responsible_companies": responsible_companies,
    }


# ---------------------------------------------------------------------------
# Transform: /submittal/getAllSubmittalItemFilter  →  clean submittal list
# ---------------------------------------------------------------------------

def transform_submittal_filter_response(raw: dict) -> dict:
    """Strip bloat from submittal filter response. Extract agent-relevant fields."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Submittal filter query failed"))

    data = raw["data"]

    # The PHP API wraps the list: {"data": {"recordsTotal": N, "data": [...]}}
    if isinstance(data, dict):
        records = data.get("data", [])
        total = data.get("recordsTotal", data.get("recordsFiltered", 0))
    else:
        records = data if isinstance(data, list) else []
        total = raw.get("recordsTotal", raw.get("total", 0))

    submittals: list[dict[str, Any]] = []
    for item in records:
        if not isinstance(item, dict):
            continue
        entry: dict[str, Any] = {
            "id": item.get("id"),
            "submittal_no": item.get("submittal_no", item.get("submittal_number", "")),
            "title": item.get("title", item.get("subject", "")),
            "revision": item.get("submittal_revision", item.get("revision", "")),
            "status": item.get("status_name", item.get("status", "")),
            "type": item.get("type_name", item.get("type", item.get("submittal_type", ""))),
            "discipline": item.get("discipline_name", item.get("discipline", "")),
            "responsible_company": item.get("responsible_company_name", item.get("responsible_company", "")),
            "ball_in_court": item.get("ball_in_court_name", item.get("ball_in_court", "")),
            "priority": item.get("priority", ""),
            "created_date": item.get("created_date", item.get("created_at", "")),
            "submit_by_date": item.get("submit_by_date", item.get("submit_by", "")),
            "required_date": item.get("required_date", item.get("required_on_site", "")),
        }
        # Include extra detail when available so the agent can answer
        # detail questions without a separate /view call.
        desc = item.get("description", "")
        if desc:
            entry["description"] = desc
        spec = item.get("spec_title") or item.get("spec", "")
        if spec:
            entry["specification"] = spec
        created_by = item.get("created_name", "")
        if created_by:
            entry["created_by"] = created_by
        metrics = item.get("review_metrics")
        if isinstance(metrics, dict) and metrics:
            entry["review_overdue"] = bool(metrics.get("overdue"))
            delay = metrics.get("delay") or metrics.get("review_delay")
            if delay and str(delay) != "0":
                entry["review_delay_days"] = delay
        submittals.append(entry)

    return {
        "total": total or len(submittals),
        "submittals": submittals,
    }


# ---------------------------------------------------------------------------
# Transform: /submittal/view  →  submittal detail
# ---------------------------------------------------------------------------

def _extract_name(obj: Any) -> str:
    """Pull a human-readable name from a nested dict or return the value as-is."""
    if obj is None:
        return ""
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        return (
            obj.get("name")
            or obj.get("option_value")
            or obj.get("company_name")
            or obj.get("first_name", "")
        )
    return str(obj)


def transform_submittal_detail_response(raw: dict) -> dict:
    """Extract submittal detail and workflow steps.

    The PHP /submittal/view response nests the core fields inside
    ``data.submittal_items`` and puts related entities (type, discipline,
    company, etc.) as separate objects under ``data``.
    """
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Submittal detail query failed"))

    data = raw["data"]

    # Core submittal fields live inside submittal_items
    item = data.get("submittal_items", {})
    if isinstance(item, list):
        item = item[0] if item else {}

    detail: dict[str, Any] = {
        "id": item.get("id", data.get("id")),
        "submittal_no": data.get("submittal_no", item.get("submittal_number", "")),
        "title": item.get("title", ""),
        "revision": item.get("submittal_revision", item.get("revision", "")),
        "status": item.get("status", ""),
        "description": item.get("description", ""),
        "priority": item.get("priority", ""),
        # Related entities are nested objects in the top-level data
        "type": _extract_name(data.get("submittal_type")),
        "discipline": _extract_name(data.get("submittal_discipline")),
        "responsible_company": _extract_name(data.get("cmp")),
        "ball_in_court": _extract_name(data.get("ball_in_court_user")),
        "created_by": data.get("created_by_name", ""),
        "created_date": data.get("created_date", ""),
        "required_date": data.get("date_required", ""),
        "lead_time": data.get("lead_time", ""),
        "project_name": data.get("project_name", ""),
        "specification": _extract_name(data.get("getspecification")),
        "current_revision": data.get("current_revision", ""),
    }

    # Revisions list
    revisions: list[dict[str, Any]] = []
    for rev in data.get("revisions", []):
        if not isinstance(rev, dict) or not rev:
            continue
        revisions.append({
            "id": rev.get("id"),
            "revision": rev.get("submittal_revision", rev.get("revision", "")),
            "status": rev.get("status", ""),
        })
    if revisions:
        detail["revisions"] = revisions

    # Workflow steps
    workflow: list[dict[str, Any]] = []
    for step in data.get("submittal_workflow", []):
        if not isinstance(step, dict):
            continue
        user_info = step.get("users", {}) or {}
        company_info = step.get("company", {}) or {}
        workflow.append({
            "level": step.get("level", ""),
            "role": step.get("type", ""),
            "user": _extract_name(user_info) if user_info else "",
            "company": _extract_name(company_info) if company_info else "",
            "designation": step.get("designation", ""),
            "status": step.get("status", ""),
        })

    detail["workflow"] = workflow

    return detail


# ---------------------------------------------------------------------------
# Transform: /submittal/get-ball-in-court-submittal  →  ball-in-court items
# ---------------------------------------------------------------------------

def transform_ball_in_court_response(raw: dict) -> dict:
    """Extract ball-in-court items."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Ball-in-court query failed"))

    data = raw["data"]

    # The PHP response nests the list under "sub_item":
    # {"data": {"status": "success", "total": N, "sub_item": [...]}}
    if isinstance(data, dict):
        records = data.get("sub_item", data.get("data", []))
        total = data.get("total", data.get("recordsTotal", 0))
    else:
        records = data if isinstance(data, list) else []
        total = raw.get("total", raw.get("recordsTotal", 0))

    items: list[dict[str, Any]] = []
    for item in records:
        if not isinstance(item, dict):
            continue
        items.append({
            "id": item.get("id"),
            "submittal_no": item.get("number", item.get("submittal_no", item.get("submittal_number", ""))),
            "title": item.get("title", item.get("Details", "")),
            "revision": item.get("rev", item.get("submittal_revision", "")),
            "status": item.get("status_name", item.get("status", "")),
            "responsible_company": item.get("responsible_company_name", item.get("responsible_company", "")),
            "ball_in_court": item.get("ball_in_court", ""),
            "created_by": item.get("created_name", ""),
            "created_date": item.get("created_at", ""),
            "required_date": item.get("required_date", item.get("Due_date", "")),
            "specification": item.get("spec_title", ""),
            "specification_no": item.get("specification_no", ""),
            "package": item.get("package_title", ""),
        })

    return {
        "total": total or len(items),
        "items": items,
    }


# ---------------------------------------------------------------------------
# Transform: /submittal/getallsubmittalItemDashboard  →  dashboard analytics
# ---------------------------------------------------------------------------

def transform_dashboard_response(raw: dict) -> dict:
    """Extract pre-computed stats + timing data from dashboard API."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Dashboard query failed"))

    data = raw["data"]

    bic_table = data.get("getBICTableData", [])
    if not isinstance(bic_table, list):
        bic_table = []

    return {
        "total_items": data.get("submittal_items_count", 0),
        "overdue_count": data.get("overdue_submittal_items", 0),
        "performance_score": data.get("performance", 0),
        "avg_review_time": data.get("avg_review_time", 0),
        "status_breakdown": data.get("piechart_data", {}),
        "bic_by_company": [
            {
                "company": c.get("company_name", ""),
                "bic_count": c.get("total_bic", 0),
                "overdue_count": c.get("total_overdue", 0),
            }
            for c in bic_table
            if not c.get("istotal")
        ],
        "bic_total": next(
            (c for c in bic_table if c.get("istotal")),
            {},
        ),
        "items": [
            {
                "id": i.get("id"),
                "title": i.get("title", ""),
                "status": i.get("status", ""),
                "priority": i.get("priority", ""),
                "required_date": i.get("required_date", ""),
                "lead_time": i.get("lead_time", ""),
                "design_time": i.get("design_time", ""),
                "internal_review_time": i.get("internal_review_time", ""),
                "review_metrics": i.get("review_metrics", {}),
            }
            for i in data.get("submittal_items", [])
        ],
    }


# ---------------------------------------------------------------------------
# Transform: /submittal-response/get-responses & official-responses
# ---------------------------------------------------------------------------

_RESPONSE_STATUS_MAP = {
    1: "Approved",
    2: "Approved as Noted",
    4: "Rejected",
    5: "Submitted",
    6: "Revise & Resubmit",
}

_STEP_TYPE_MAP = {
    0: "Submitter",
    2: "Reviewer/Approver",
    3: "Manager",
}


def _response_status_name(code: int) -> str:
    return _RESPONSE_STATUS_MAP.get(code, f"Unknown ({code})")


def _step_type_name(code: int) -> str:
    return _STEP_TYPE_MAP.get(code, f"Unknown ({code})")


def transform_responses(raw: dict) -> dict:
    """Clean response chain, extract reviewer identity + doc links."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Response query failed"))

    responses = []
    for r in raw["data"]:
        if not isinstance(r, dict):
            continue

        doc_refs = []
        for d in r.get("docs", []):
            if not isinstance(d, dict):
                continue
            dm = d.get("DMDocDetail")
            if isinstance(dm, dict):
                doc_refs.append({
                    "doc_no": dm.get("document_no", ""),
                    "title": dm.get("document_title", ""),
                    "revision": dm.get("revision", ""),
                })

        responses.append({
            "reviewer": r.get("name", ""),
            "company": r.get("user_company", ""),
            "designation": r.get("designation", ""),
            "status": _response_status_name(r.get("response_status", 0)),
            "status_code": r.get("response_status", 0),
            "comment": r.get("response_details", ""),
            "is_official": bool(r.get("official_response", 0)),
            "responded_at": r.get("created_at", ""),
            "step_type": _step_type_name(r.get("type", 0)),
            "doc_count": len(r.get("docs", [])),
            "doc_refs": doc_refs,
        })

    return {"responses": responses}


# ---------------------------------------------------------------------------
# Transform: /submittal/getAllPackage  →  package index
# ---------------------------------------------------------------------------

def transform_packages(raw: dict) -> dict:
    """Extract package list from getAllPackage response."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Package list query failed"))

    packages = []
    for p in raw["data"]:
        if not isinstance(p, dict):
            continue
        packages.append({
            "id": p.get("id"),
            "title": p.get("title", ""),
            "description": p.get("description", ""),
            "created_by": p.get("created_name", p.get("created_by", "")),
            "created_at": p.get("created_at", ""),
        })

    return {
        "total": len(packages),
        "packages": packages,
    }


# ---------------------------------------------------------------------------
# Transform: /submittal/view-package  →  package detail
# ---------------------------------------------------------------------------

def transform_package_detail(raw: dict) -> dict:
    """Extract package metadata and attached documents."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Package detail query failed"))

    data = raw["data"]
    pkg = data if isinstance(data, dict) else {}

    docs = []
    for d in pkg.get("package_docs", []):
        if not isinstance(d, dict):
            continue
        docs.append({
            "file_name": d.get("doc_name", d.get("file_name", "")),
            "size": d.get("doc_size", d.get("size", "")),
            "url": d.get("doc_url", d.get("url", "")),
            "created_by": d.get("created_name", ""),
            "created_at": d.get("created_at", ""),
        })

    return {
        "id": pkg.get("id"),
        "title": pkg.get("title", ""),
        "description": pkg.get("description", ""),
        "created_by": pkg.get("created_name", pkg.get("created_by", "")),
        "created_at": pkg.get("created_at", ""),
        "documents": docs,
    }


# ---------------------------------------------------------------------------
# Transform: /submittal/get-exist-items  →  package items
# ---------------------------------------------------------------------------

def transform_package_items(raw: dict) -> dict:
    """Extract submittal items within a package."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Package items query failed"))

    items = []
    records = raw["data"]
    if isinstance(records, dict):
        records = records.get("data", records.get("items", []))
    if not isinstance(records, list):
        records = []

    for item in records:
        if not isinstance(item, dict):
            continue
        items.append({
            "id": item.get("id"),
            "submittal_no": item.get("submittal_no", item.get("submittal_number", "")),
            "title": item.get("title", item.get("subject", "")),
            "status": item.get("status_name", item.get("status", "")),
            "submittal_type": item.get("type_name", item.get("submittal_type", "")),
            "company_name": item.get("company_name", item.get("responsible_company_name", "")),
            "specification_title": item.get("specification_title", item.get("spec_title", "")),
        })

    return {
        "total": len(items),
        "items": items,
    }


# ---------------------------------------------------------------------------
# Transform: /submittals-workflow/get-templates  →  workflow templates
# ---------------------------------------------------------------------------

def transform_workflow_templates(raw: dict) -> dict:
    """Extract workflow template list."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Workflow templates query failed"))

    templates = []
    for t in raw["data"]:
        if not isinstance(t, dict):
            continue
        templates.append({
            "id": t.get("id"),
            "name": t.get("name", ""),
            "status": "Active" if t.get("status") == 1 else "Inactive",
            "last_modified_by": t.get("last_modified_by", t.get("modified_by", "")),
            "last_modified_on": t.get("last_modified_on", t.get("modified_at", "")),
        })

    return {
        "total": len(templates),
        "templates": templates,
    }


# ---------------------------------------------------------------------------
# Transform: /submittal/getDraftSubmittals  →  draft pipeline
# ---------------------------------------------------------------------------

def transform_draft_submittals(raw: dict) -> dict:
    """Extract draft submittals for pipeline visibility."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Draft submittals query failed"))

    drafts = []
    for d in raw["data"]:
        if not isinstance(d, dict):
            continue
        drafts.append({
            "id": d.get("id"),
            "submittal_no": d.get("submittal_no", d.get("submittal_number", "")),
            "title": d.get("title", d.get("subject", "")),
            "status": d.get("status", 2),
            "manager_name": d.get("manager_name", ""),
            "initiated_by": d.get("initiated_by", d.get("created_name", "")),
            "created_date": d.get("created_date", ""),
            "created_time": d.get("created_time", ""),
        })

    return {
        "total": len(drafts),
        "drafts": drafts,
    }


# ---------------------------------------------------------------------------
# Request builder helpers
# ---------------------------------------------------------------------------

def _resolve_ids(value: str | None, options: list[dict]) -> list[int]:
    """Match a human-readable filter value to numeric IDs.

    Matches against name or alias (case-insensitive).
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
                or term_lower == opt.get("alias", "").lower()
            ):
                ids.append(opt["id"])
                break
    return ids


def build_submittal_filter_request(
    project_id: int,
    user_id: int,
    schema_cache: dict,
    *,
    status: str | None = None,
    submittal_type: str | None = None,
    responsible_company: str | None = None,
    search: str | None = None,
    include_previous_revisions: bool = False,
    start: int = 0,
    limit: int = 50,
) -> dict:
    """Build the raw API request body for getAllSubmittalItemFilter."""

    type_ids = _resolve_ids(submittal_type, schema_cache.get("types", []))
    status_ids = _resolve_ids(status, schema_cache.get("statuses", []))
    company_ids = _resolve_ids(responsible_company, schema_cache.get("responsible_companies", []))

    return {
        "project_id": project_id,
        "user_id": str(user_id),
        "get_previous_revision": 1 if include_previous_revisions else 0,
        "type_filter": type_ids[0] if type_ids else 0,
        "status_filter": status_ids[0] if status_ids else -1,
        "responsible_company": company_ids[0] if company_ids else 0,
        "created_filter": 0,
        "start": start,
        "length": limit,
        "search_keywords": search or "",
        "columns": [{}],
        "draw": 0,
    }
