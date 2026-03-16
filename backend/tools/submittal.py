"""LangChain tool definitions for the Submittal Agent.

Factory function returns 4 @tool functions that query Zepth Submittal APIs.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request
from backend.tools.submittal_middleware import (
    build_submittal_filter_request,
    transform_ball_in_court_response,
    transform_submittal_detail_response,
    transform_submittal_filter_response,
    transform_submittal_index_response,
    transform_dashboard_response,
    transform_responses,
    transform_packages,
    transform_package_detail,
    transform_package_items,
    transform_workflow_templates,
    transform_draft_submittals,
)

logger = logging.getLogger(__name__)

# Module-level schema cache: {project_id: clean_schema_dict}
_schema_cache: dict[int, dict] = {}


def _parse_boundary_date(
    value: str, *, end_of_day: bool = False,
) -> datetime | str:
    """Parse an ISO date string into a timezone-aware datetime.

    Returns a ``datetime`` on success or an error message string on failure.
    """
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            if end_of_day:
                dt = dt.replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
            else:
                dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return f"Invalid date value: {value!r}. Use YYYY-MM-DD format with a valid calendar date (e.g. 2026-02-28, not 2026-02-31)."


def _filter_by_date(
    items: list[dict],
    date_from: str | None,
    date_to: str | None,
) -> list[dict] | dict:
    """Client-side date filter on the ``created_date`` field.

    Accepts ISO date strings (YYYY-MM-DD). Returns filtered list on success
    or an ``{"error": ...}`` dict if a date string is invalid.
    """
    from_dt = None
    to_dt = None
    if date_from:
        from_dt = _parse_boundary_date(date_from)
        if isinstance(from_dt, str):
            return {"error": from_dt}
    if date_to:
        to_dt = _parse_boundary_date(date_to, end_of_day=True)
        if isinstance(to_dt, str):
            return {"error": to_dt}

    filtered = []
    for item in items:
        created = item.get("created_date", "")
        if not created:
            continue
        try:
            item_dt = datetime.fromisoformat(str(created))
            if item_dt.tzinfo is None:
                item_dt = item_dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if from_dt and item_dt < from_dt:
            continue
        if to_dt and item_dt > to_dt:
            continue
        filtered.append(item)
    return filtered


def _resolve_status_names(items: list[dict], schema: dict) -> None:
    """Replace numeric ``status`` values with human-readable names in-place.

    Uses the schema's status list to map IDs.  If the status is already a
    non-numeric string it is left unchanged.
    """
    statuses = schema.get("statuses", [])
    if not statuses:
        return

    id_to_name: dict[int, str] = {}
    for s in statuses:
        sid = s.get("id")
        name = s.get("name", "")
        if sid is not None and name:
            id_to_name[sid] = name

    if not id_to_name:
        return

    for item in items:
        val = item.get("status")
        if val is None:
            continue
        # If it's already a readable string, skip
        if isinstance(val, str) and not val.isdigit():
            continue
        # Convert to int for lookup
        try:
            numeric = int(val)
        except (ValueError, TypeError):
            continue
        if numeric in id_to_name:
            item["status"] = id_to_name[numeric]


def create_submittal_tools(auth, base_url: str, **kwargs) -> list:
    """Create and return the 12 submittal tools bound to *auth* and *base_url*."""

    @tool
    def get_submittal_schema(project_id: str) -> dict:
        """Get the submittal register schema and filter options for a project.

        Returns valid filter values (submittal types, statuses, responsible companies).
        Call this first to understand what filters are available.

        Args:
            project_id: The Zepth project ID (e.g., '249')
        """
        pid = int(project_id)
        if pid in _schema_cache:
            return _schema_cache[pid]

        headers = auth.get_auth_headers()
        token = auth.get_valid_token()
        raw = safe_request(
            "POST", f"{base_url}/submittal/index",
            headers=headers,
            json={"project_id": pid, "user_id": auth.user_id, "token": token},
            context="fetching submittal schema",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        clean = transform_submittal_index_response(raw)
        _schema_cache[pid] = clean
        return clean

    @tool
    def get_submittals(
        project_id: str,
        status: Optional[str] = None,
        submittal_type: Optional[str] = None,
        responsible_company: Optional[str] = None,
        search: Optional[str] = None,
        include_previous_revisions: bool = False,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        start: int = 0,
        limit: int = 50,
    ) -> dict:
        """Get filtered list of submittals from the register.

        Use filters to narrow results. Multiple filters are AND-combined.
        For status, use exact values from the schema (e.g., 'Active', 'Completed').
        For submittal_type, use the name from the schema.
        For responsible_company, use the company name from the schema.

        Args:
            project_id: The Zepth project ID
            status: Status filter (name from schema, e.g. 'Active', 'Completed', 'Rejected')
            submittal_type: Submittal type filter (name from schema)
            responsible_company: Responsible company filter (name from schema)
            search: Free text search across submittal fields
            include_previous_revisions: Include older revisions (default False)
            date_from: ISO date string (YYYY-MM-DD) — only return submittals created on or after this date
            date_to: ISO date string (YYYY-MM-DD) — only return submittals created on or before this date
            start: Offset for pagination (starts at 0)
            limit: Results per page (default 50)
        """
        pid = int(project_id)

        # Ensure schema is cached
        if pid not in _schema_cache:
            get_submittal_schema.invoke(project_id)

        schema = _schema_cache[pid]

        body = build_submittal_filter_request(
            project_id=pid,
            user_id=auth.user_id,
            schema_cache=schema,
            status=status,
            submittal_type=submittal_type,
            responsible_company=responsible_company,
            search=search,
            include_previous_revisions=include_previous_revisions,
            start=start,
            limit=limit,
        )
        body["token"] = auth.get_valid_token()

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/submittal/getAllSubmittalItemFilter",
            headers=headers, json=body, context="filtering submittals",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        result = transform_submittal_filter_response(raw)

        # Resolve numeric status values to human-readable names using schema
        _resolve_status_names(result.get("submittals", []), schema)

        # Client-side date filtering (Zepth API has no native date params)
        if date_from or date_to:
            date_result = _filter_by_date(
                result.get("submittals", []), date_from, date_to,
            )
            if isinstance(date_result, dict):
                return {"error": date_result["error"], "submittals": [], "total": 0}
            result["submittals"] = date_result
            result["total"] = len(result["submittals"])

        return result

    @tool
    def get_submittal_detail(project_id: str, submittal_id: str) -> dict:
        """Get full details for a single submittal including its workflow chain.

        Use the numeric ``id`` returned by get_submittals for submittal_id.

        Args:
            project_id: The Zepth project ID (numeric, e.g. '67')
            submittal_id: The numeric submittal ID (e.g. '336')
        """
        pid = int(project_id)
        sid = int(submittal_id)

        headers = auth.get_auth_headers()
        token = auth.get_valid_token()
        raw = safe_request(
            "POST", f"{base_url}/submittal/view",
            headers=headers,
            json={
                "submittal_id": sid,
                "project_id": pid,
                "user_id": str(auth.user_id),
                "token": token,
            },
            context="fetching submittal detail",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw

        if raw.get("status") != "success":
            return {"error": raw.get("message", "Submittal not found")}

        return transform_submittal_detail_response(raw)

    @tool
    def get_ball_in_court(
        project_id: str,
        user_name: Optional[str] = None,
        status: Optional[str] = None,
        submittal_type: Optional[str] = None,
        search: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> dict:
        """Get pending action items (ball-in-court) for submittals.

        Shows which submittals are waiting for action from a specific user
        or across the project.

        Args:
            project_id: The Zepth project ID
            user_name: Filter by user name who has the ball in their court
            status: Filter by submittal status
            submittal_type: Filter by submittal type
            search: Free text search
            date_from: ISO date string (YYYY-MM-DD) — only return items created on or after this date
            date_to: ISO date string (YYYY-MM-DD) — only return items created on or before this date
        """
        pid = int(project_id)

        # Ensure schema is cached for ID resolution
        if pid not in _schema_cache:
            get_submittal_schema.invoke(project_id)

        schema = _schema_cache[pid]

        from backend.tools.submittal_middleware import _resolve_ids

        type_ids = _resolve_ids(submittal_type, schema.get("types", []))
        status_ids = _resolve_ids(status, schema.get("statuses", []))

        body: dict = {
            "project_id": pid,
            "user_id": str(auth.user_id),
            "type_filter": type_ids[0] if type_ids else 0,
            "responsible_company": 0,
            "status_filter": status_ids[0] if status_ids else -1,
            "created_users": [],
            "search_keywords": search or "",
            "token": auth.get_valid_token(),
        }

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/submittal/get-ball-in-court-submittal",
            headers=headers, json=body, context="fetching ball-in-court submittals",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        result = transform_ball_in_court_response(raw)

        # Client-side filter by user_name if provided
        if user_name:
            user_lower = user_name.lower()
            result["items"] = [
                item for item in result["items"]
                if user_lower in (item.get("ball_in_court") or "").lower()
            ]
            result["total"] = len(result["items"])

        # Client-side date filtering
        if date_from or date_to:
            date_result = _filter_by_date(
                result.get("items", []), date_from, date_to,
            )
            if isinstance(date_result, dict):
                return {"error": date_result["error"], "items": [], "total": 0}
            result["items"] = date_result
            result["total"] = len(result["items"])

        return result

    @tool
    def get_submittal_dashboard(
        project_id: str,
        status: Optional[str] = None,
        submittal_type: Optional[str] = None,
        responsible_company: Optional[str] = None,
    ) -> dict:
        """Get pre-computed submittal dashboard analytics including status
        breakdown, overdue counts, performance score, average review time,
        and ball-in-court counts per company.

        Use this as the FIRST call in dashboard report and risk sweep flows.
        Returns instant KPIs without needing multiple filtered API calls.
        For Q&A queries needing resolved names, use get_submittals instead.

        Args:
            project_id: The Zepth project ID (e.g., '249')
            status: Optional status filter (use -1 for all statuses including Closed)
            submittal_type: Optional submittal type filter (name from schema)
            responsible_company: Optional company filter (name from schema)
        """
        pid = int(project_id)

        # Resolve filter names to IDs if schema is cached
        if pid not in _schema_cache:
            get_submittal_schema.invoke(project_id)
        schema = _schema_cache.get(pid, {})

        from backend.tools.submittal_middleware import _resolve_ids
        type_ids = _resolve_ids(submittal_type, schema.get("types", []))
        status_ids = _resolve_ids(status, schema.get("statuses", []))
        company_ids = _resolve_ids(responsible_company, schema.get("responsible_companies", []))

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/submittal/getallsubmittalItemDashboard",
            headers=headers,
            json={
                "project_id": pid,
                "user_id": auth.user_id,
                "get_previous_revision": 0,
                "type_filter": type_ids[0] if type_ids else 0,
                "status_filter": status_ids[0] if status_ids else -1,
                "responsible_company": company_ids[0] if company_ids else 0,
                "created_filter": 0,
            },
            context="fetching submittal dashboard",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_dashboard_response(raw)

    @tool
    def get_submittal_responses(
        project_id: str,
        submittal_item_id: str,
        approver_id: int = 0,
    ) -> dict:
        """Get the full response chain for a submittal item — every reviewer's
        response at every workflow step.

        Each response includes reviewer identity, company, designation,
        response status, comment text, official response flag, and any
        attached Document Register items.

        Use this for full audit trail queries like "Show me every comment
        and action on this submittal."

        Args:
            project_id: The Zepth project ID
            submittal_item_id: The numeric submittal item ID
            approver_id: Filter to specific approver (0 = all approvers)
        """
        pid = int(project_id)
        sid = int(submittal_item_id)

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/submittal-response/get-responses",
            headers=headers,
            json={
                "submittal_item_id": sid,
                "approver_id": approver_id,
                "project_id": pid,
                "user_id": auth.user_id,
            },
            context="fetching submittal responses",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_responses(raw)

    @tool
    def get_official_responses(
        project_id: str,
        submittal_item_id: str,
        approver_id: int = 0,
    ) -> dict:
        """Get only the official responses for a submittal item — the formal
        review record (responses where official_response=1).

        Use this for formal queries like "What was the official verdict on
        this submittal?" For full audit trails, use get_submittal_responses.

        Args:
            project_id: The Zepth project ID
            submittal_item_id: The numeric submittal item ID
            approver_id: Filter to specific approver (0 = all approvers)
        """
        pid = int(project_id)
        sid = int(submittal_item_id)

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/submittal-response/official-responses",
            headers=headers,
            json={
                "submittal_item_id": sid,
                "approver_id": approver_id,
                "project_id": pid,
                "user_id": auth.user_id,
            },
            context="fetching official responses",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_responses(raw)

    @tool
    def get_all_packages(project_id: str) -> dict:
        """Get all submittal packages on a project.

        Returns a lightweight list: id, title, description, created_by,
        and created_at per package. Use this to discover packages, then
        drill into specific packages with get_package_items.

        Args:
            project_id: The Zepth project ID
        """
        pid = int(project_id)

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/submittal/getAllPackage",
            headers=headers,
            json={
                "project_id": pid,
                "user_id": auth.user_id,
                "type_filter": 0,
                "status_filter": 0,
                "responsible_company": 0,
                "created_filter": 0,
            },
            context="fetching submittal packages",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_packages(raw)

    @tool
    def get_package_detail(project_id: str, package_id: str) -> dict:
        """Get package metadata and attached documents for a specific package.

        Returns package info plus all documents attached at the package level
        with file name, size, URL, and creation info.

        Args:
            project_id: The Zepth project ID
            package_id: The numeric package ID from get_all_packages
        """
        pid = int(project_id)
        pkg_id = int(package_id)

        headers = auth.get_auth_headers()
        token = auth.get_valid_token()
        raw = safe_request(
            "POST", f"{base_url}/submittal/view-package",
            headers=headers,
            json={
                "id": pkg_id,
                "project_id": pid,
                "user_id": str(auth.user_id),
                "token": token,
            },
            context="fetching package detail",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_package_detail(raw)

    @tool
    def get_package_items(project_id: str, package_id: str) -> dict:
        """Get all submittal items within a specific package.

        Each item includes status, submittal_type (resolved name),
        company_name, and specification_title. Use this to compute
        per-package health: count Open, Closed, Rejected, Revise &
        Resubmit items and flag at-risk packages.

        Args:
            project_id: The Zepth project ID
            package_id: The numeric package ID from get_all_packages
        """
        pid = int(project_id)
        pkg_id = int(package_id)

        headers = auth.get_auth_headers()
        token = auth.get_valid_token()
        raw = safe_request(
            "POST", f"{base_url}/submittal/get-exist-items",
            headers=headers,
            json={
                "pid": pkg_id,
                "project_id": pid,
                "user_id": str(auth.user_id),
                "token": token,
            },
            context="fetching package items",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_package_items(raw)

    @tool
    def get_workflow_templates(project_id: str) -> dict:
        """Get the list of workflow templates configured for a project.

        Each template has id, name, status (Active/Inactive), and who
        last modified it. Use for configuration health checks and to
        explain why certain submittals follow specific review chains.

        Args:
            project_id: The Zepth project ID
        """
        pid = int(project_id)

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/submittals-workflow/get-templates",
            headers=headers,
            json={
                "project_id": pid,
                "user_id": auth.user_id,
            },
            context="fetching workflow templates",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_workflow_templates(raw)

    @tool
    def get_draft_submittals(project_id: str) -> dict:
        """Get all submittals in Draft status (pipeline visibility).

        Drafts are invisible to the filter API and represent submittals
        being prepared but not yet submitted. This gives a forward-looking
        view of the submittal pipeline.

        Args:
            project_id: The Zepth project ID
        """
        pid = int(project_id)

        headers = auth.get_auth_headers()
        token = auth.get_valid_token()
        raw = safe_request(
            "POST", f"{base_url}/submittal/getDraftSubmittals",
            headers=headers,
            json={
                "project_id": pid,
                "user_id": str(auth.user_id),
                "token": token,
            },
            context="fetching draft submittals",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_draft_submittals(raw)

    return [
        get_submittal_schema, get_submittals, get_submittal_detail, get_ball_in_court,
        get_submittal_dashboard, get_submittal_responses, get_official_responses,
        get_all_packages, get_package_detail, get_package_items,
        get_workflow_templates, get_draft_submittals,
    ]
