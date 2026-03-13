"""LangChain tool definitions for the RFI Agent.

Factory function returns @tool functions that query Zepth RFI APIs.
"""

from __future__ import annotations

import logging

import httpx
from langchain_core.tools import tool

from backend.tools.rfi_middleware import (
    transform_rfi_detail_response,
    transform_rfi_index_response,
    transform_rfi_list_response,
)

logger = logging.getLogger(__name__)

# Module-level schema cache: {project_id: clean_schema_dict}
_schema_cache: dict[int, dict] = {}

# Module-level RFI list cache: {project_id: raw_rfi_list (list of dicts)}
_rfi_list_cache: dict[int, list[dict]] = {}

# Shared httpx timeout for slow Zepth APIs
_TIMEOUT = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0)


def _fetch_rfi_list_raw(auth, base_url: str, pid: int) -> list[dict]:
    """Fetch and cache the raw RFI list for a project. Returns list of RFI dicts."""
    if pid in _rfi_list_cache:
        return _rfi_list_cache[pid]

    try:
        headers = auth.get_auth_headers()
        token = auth.get_valid_token()
        resp = httpx.post(
            f"{base_url}/request-for-information/getRfiList",
            headers=headers,
            json={
                "project_id": pid,
                "user_id": str(auth.user_id),
                "token": token,
                "filter_type": "item",
                "filter_rfi_status": "all",
                "filter_responsible_company": 0,
                "filter_rfi_ball_in_court": 0,
                "bal_filter_rfi_status": "all",
                "bal_filter_responsible_company": 0,
            },
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        payload = resp.json()

        if payload.get("status") != "success" or "data" not in payload:
            return []

        records = payload["data"].get("rfi_list", [])
        _rfi_list_cache[pid] = records
        return records
    except Exception:
        logger.exception("Failed to fetch RFI list for project %s", pid)
        return []


def _resolve_rfi_database_id(records: list[dict], rfi_id_str: str) -> int | None:
    """Resolve an rfi_id input to the correct database ID.

    The agent may pass:
      - A database ID like '119' (correct)
      - A sequence number like '1' (from RFI/01)
      - An RFI number like 'RFI/01'
      - A title like 'Sample Test RFI 01'

    This function checks the list to find the correct database ID.
    """
    rfi_id_clean = rfi_id_str.strip()

    # 1. Check if it's already a valid database ID
    try:
        rid = int(rfi_id_clean)
        for r in records:
            if r.get("id") == rid:
                return rid
    except (ValueError, TypeError):
        pass

    # 2. Try matching as RFI number (e.g., "RFI/01")
    rfi_id_upper = rfi_id_clean.upper()
    for r in records:
        rfi_num = (r.get("rfi_number") or "").strip().upper()
        if rfi_num == rfi_id_upper:
            return r.get("id")

    # 3. Try matching as a sequence number (e.g., "1" → "RFI/01")
    try:
        seq = int(rfi_id_clean)
        padded = f"{seq:02d}"
        for r in records:
            rfi_num = (r.get("rfi_number") or "").strip().upper()
            if rfi_num == f"RFI/{padded}" or rfi_num == f"RFI/{seq}":
                return r.get("id")
    except (ValueError, TypeError):
        pass

    # 4. Try matching by title (case-insensitive)
    rfi_id_lower = rfi_id_clean.lower()
    for r in records:
        title = (r.get("title") or "").strip().lower()
        if title == rfi_id_lower:
            return r.get("id")

    # 5. Try partial title match (title contains the search string)
    for r in records:
        title = (r.get("title") or "").strip().lower()
        if rfi_id_lower in title or title in rfi_id_lower:
            return r.get("id")

    return None


def create_rfi_tools(auth, base_url: str, projects: list[dict] | None = None) -> list:
    """Create and return the RFI tools bound to *auth* and *base_url*."""

    @tool
    def get_rfi_schema(project_id: str) -> dict:
        """Get RFI module schema and project context.

        Call this first to initialize the agent's understanding of the project.
        Returns project metadata, client info, and user role.

        Args:
            project_id: The Zepth project ID (e.g., '67')
        """
        pid = int(project_id)
        if pid in _schema_cache:
            return _schema_cache[pid]

        headers = auth.get_auth_headers()
        token = auth.get_valid_token()
        resp = httpx.post(
            f"{base_url}/request-for-information/index",
            headers=headers,
            json={
                "project_id": pid,
                "user_id": str(auth.user_id),
                "token": token,
            },
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        clean = transform_rfi_index_response(resp.json())
        _schema_cache[pid] = clean
        return clean

    @tool
    def get_rfi_list(project_id: str) -> dict:
        """Get the list of all RFIs for a project.

        Returns all RFI records with their metadata including title, status,
        priority, responsible company, due date, ball-in-court, created by,
        and overdue status. Use this tool when the user asks for RFI records,
        RFI lists, summaries, or aggregate data for a project.

        Args:
            project_id: The Zepth project ID (e.g., '67')
        """
        pid = int(project_id)

        # Clear the cache so we get fresh data, then re-cache
        _rfi_list_cache.pop(pid, None)
        records = _fetch_rfi_list_raw(auth, base_url, pid)

        if not records:
            return {"error": "RFI list not found or empty"}

        # Build the clean transformed response from cached raw data
        raw_payload = {
            "status": "success",
            "data": {"rfi_list": records},
        }
        return transform_rfi_list_response(raw_payload)

    @tool
    def get_rfi_detail(project_id: str, rfi_id: str) -> dict:
        """Get full details for a single RFI.

        Returns complete RFI metadata including title, status, priority,
        location, approver chain, all reviewer responses, ball-in-court,
        and distribution list.

        Args:
            project_id: The Zepth project ID (e.g., '67')
            rfi_id: The RFI identifier. Can be a database ID (e.g., '119'),
                    an RFI number (e.g., 'RFI/01'), a sequence number
                    (e.g., '1'), or a title (e.g., 'Sample Test RFI 01').
                    The tool will resolve it automatically.
        """
        pid = int(project_id)

        # Fetch or use cached RFI list to resolve the correct database ID
        records = _fetch_rfi_list_raw(auth, base_url, pid)
        resolved_id = _resolve_rfi_database_id(records, rfi_id) if records else None

        if resolved_id is None:
            # Fallback: try using rfi_id directly as database ID
            try:
                resolved_id = int(rfi_id)
            except (ValueError, TypeError):
                return {
                    "error": f"Could not find RFI matching '{rfi_id}' in project {pid}. "
                    f"Use get_rfi_list first to see available RFIs."
                }

        try:
            headers = auth.get_auth_headers()
            token = auth.get_valid_token()
            resp = httpx.post(
                f"{base_url}/request-for-information/details",
                headers=headers,
                json={
                    "rfi_id": resolved_id,
                    "project_id": pid,
                    "user_id": str(auth.user_id),
                    "token": token,
                },
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:
            logger.exception(
                "Failed to fetch RFI detail (project=%s, rfi_id=%s)", pid, resolved_id
            )
            return {"error": f"Failed to fetch RFI details: {exc}"}

        if payload.get("status") != "success":
            return {"error": payload.get("message", "RFI not found")}

        return transform_rfi_detail_response(payload)

    @tool
    def get_rfi_portfolio_summary() -> dict:
        """Get an aggregated RFI summary across ALL projects in the portfolio.

        Use this tool when the user asks about RFIs "across the portfolio",
        "across all projects", wants a portfolio-level overview, or wants to
        compare RFI metrics between projects. This tool fetches RFI data from
        every accessible project and returns pre-aggregated totals plus
        per-project breakdowns.

        Takes no arguments — it automatically queries all projects the user
        has access to.

        Returns a dict with:
        - portfolio_totals: {total_projects_queried, total_rfis, open, closed,
          submitted, overdue}
        - per_project: list of per-project breakdowns
        - errors: list of any project-level errors

        IMPORTANT: When presenting results, always start by stating how many
        projects were queried (from total_projects_queried) to confirm complete
        portfolio coverage. If only 1 project exists, still frame it as a
        portfolio-wide response.
        """
        if not projects:
            return {"error": "No projects available in the portfolio."}

        portfolio_totals = {
            "total_projects_queried": 0,
            "total_rfis": 0,
            "open": 0,
            "closed": 0,
            "submitted": 0,
            "overdue": 0,
        }
        per_project = []
        errors = []

        for proj in projects:
            pid = proj.get("project_id") or proj.get("id")
            if pid is None:
                continue
            pid = int(pid)
            proj_name = proj.get("project_name") or proj.get("name", f"Project {pid}")
            proj_code = proj.get("project_code") or proj.get("code", "")

            try:
                records = _fetch_rfi_list_raw(auth, base_url, pid)
            except Exception as exc:
                logger.exception("Portfolio summary: failed for project %s", pid)
                errors.append({"project_id": pid, "project_name": proj_name, "error": str(exc)})
                continue

            counts = {"total_rfis": 0, "open": 0, "closed": 0, "submitted": 0, "overdue": 0}
            for r in records:
                counts["total_rfis"] += 1
                status = r.get("rfi_status")
                if status == 3:
                    counts["open"] += 1
                elif status == 4:
                    counts["closed"] += 1
                elif status == 1:
                    counts["submitted"] += 1
                if r.get("over_due") and status != 4:
                    counts["overdue"] += 1

            per_project.append({
                "project_id": pid,
                "project_name": proj_name,
                "project_code": proj_code,
                **counts,
            })

            portfolio_totals["total_projects_queried"] += 1
            for key in ("total_rfis", "open", "closed", "submitted", "overdue"):
                portfolio_totals[key] += counts[key]

        return {
            "portfolio_totals": portfolio_totals,
            "per_project": per_project,
            "errors": errors,
        }

    tools = [get_rfi_schema, get_rfi_list, get_rfi_detail]
    if projects:
        tools.append(get_rfi_portfolio_summary)
    return tools
