"""LangChain tool definitions for the Zepth Core Document Register Agent.

Calls the Zepth Core Express API (Supabase-backed, port 4000).
Factory function returns 7 @tool functions bound to auth credentials.

API reference: /var/www/html/zepth_core/zepth-core-platform/server/src/routes/
Auth: requireAuth middleware accepts Bearer token from Authorization header
      OR req.body.token (legacy). Tools send both for maximum compatibility.

Response envelope (all endpoints):
  { status: 'success'|'error', message: str, code: int,
    data?: T[], total?: int, page?: int, page_size?: int }
"""

from __future__ import annotations

import logging
from collections import Counter
from datetime import datetime, timezone
from typing import Optional

from langchain_core.tools import tool

from backend.config import get_settings
from backend.tools.http_client import safe_request, EXTENDED_TIMEOUT

logger = logging.getLogger(__name__)

# Module-level config cache: {project_id: config_dict}
_config_cache: dict[int, dict] = {}


def create_core_doc_tools(auth, base_url: str, **kwargs) -> list:
    """Create and return the 7 Zepth Core document register tools bound to *auth*.

    Note: base_url is ignored — uses get_settings().core_api_base_url instead,
    since this agent targets the new Zepth Core API, not the legacy Zepth backend.
    """
    _base = get_settings().core_api_base_url.rstrip("/")

    def _auth_body() -> dict:
        """Common auth fields included in every request body."""
        return {
            "token": auth.get_valid_token(),
            "user_id": str(auth.user_id),
        }

    def _is_error(raw) -> bool:
        """Return True if raw is a safe_request error or an API error envelope."""
        if not isinstance(raw, dict):
            return False
        if "error" in raw:
            return True
        if raw.get("status") == "error":
            return True
        return False

    def _data(raw, default=None):
        """Extract .data from the API success envelope."""
        if default is None:
            default = []
        if isinstance(raw, list):
            return raw
        if isinstance(raw, dict):
            if _is_error(raw):
                return default
            return raw.get("data", default)
        return default

    def _user_name(users_obj) -> str:
        if not users_obj or not isinstance(users_obj, dict):
            return ""
        return f"{users_obj.get('first_name', '')} {users_obj.get('last_name', '')}".strip()

    def _parse_dt(date_str: str | None, end_of_day: bool = False) -> datetime | None:
        """Parse ISO date string to timezone-aware datetime. Returns None on failure."""
        if not date_str:
            return None
        try:
            dt = datetime.fromisoformat(date_str)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if end_of_day:
                dt = dt.replace(hour=23, minute=59, second=59)
            return dt
        except ValueError:
            return None

    def _in_date_range(created_at: str, from_dt: datetime | None, to_dt: datetime | None) -> bool:
        """Return True if created_at falls within [from_dt, to_dt]."""
        if not from_dt and not to_dt:
            return True
        if not created_at:
            return False
        doc_dt = _parse_dt(created_at)
        if doc_dt is None:
            return False
        if from_dt and doc_dt < from_dt:
            return False
        if to_dt and doc_dt > to_dt:
            return False
        return True

    def _resolve_core_doc_id(project_id: int, identifier: str) -> int:
        """Resolve a document number, title, or search term to a numeric document ID."""
        body = {
            **_auth_body(),
            "project_id": project_id,
            "folder": "register",
            "search": identifier,
            "page": 0,
            "page_size": 5,
        }
        raw = safe_request(
            "POST", f"{_base}/documents/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="resolving document ID",
        )
        docs = _data(raw, [])
        if docs and isinstance(docs, list):
            return int(docs[0]["id"])
        raise ValueError(f"No document found matching '{identifier}' in project {project_id}")

    def _paginate_all_docs(pid: int, base_body: dict, page_size: int = 200) -> list:
        """Fetch all document pages and return a flat list of raw document dicts."""
        body = {**base_body, "page": 0, "page_size": page_size}
        raw = safe_request(
            "POST", f"{_base}/documents/list",
            headers=auth.get_auth_headers(),
            json=body,
            timeout=EXTENDED_TIMEOUT,
            context="paginating all documents",
        )
        if _is_error(raw) or not isinstance(raw, dict):
            return []
        total = raw.get("total", 0)
        items = _data(raw, [])
        if not isinstance(items, list):
            return []

        # Fetch remaining pages
        fetched = len(items)
        page = 1
        while fetched < total:
            next_body = {**body, "page": page}
            next_raw = safe_request(
                "POST", f"{_base}/documents/list",
                headers=auth.get_auth_headers(),
                json=next_body,
                timeout=EXTENDED_TIMEOUT,
                context=f"paginating documents page {page}",
            )
            if _is_error(next_raw) or not isinstance(next_raw, dict):
                break
            batch = _data(next_raw, [])
            if not batch:
                break
            items.extend(batch)
            fetched += len(batch)
            page += 1

        return items

    # ── Tool 1 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_doc_config(project_id: str) -> dict:
        """Get the full document configuration for a project.

        Returns all document types (with sub-types), disciplines (with sub-disciplines),
        statuses, levels, transmittal purposes, mail types, and numbering/revision rules.
        Call this first to resolve filter names to IDs before querying documents.

        Responses are cached per project — safe to call multiple times.

        Args:
            project_id: The Zepth Core project ID (e.g., '2')
        """
        pid = int(project_id)
        if pid in _config_cache:
            return _config_cache[pid]

        raw = safe_request(
            "POST", f"{_base}/doc-config/full",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "project_id": pid},
            context="fetching core doc config",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch doc config"}
        result = _data(raw, {})
        if isinstance(result, dict) and result:
            _config_cache[pid] = result
        return result

    # ── Tool 2 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_documents(
        project_id: str,
        search: Optional[str] = None,
        type_id: Optional[int] = None,
        discipline_id: Optional[int] = None,
        status_id: Optional[int] = None,
        level_id: Optional[int] = None,
        location_id: Optional[int] = None,
        stage: Optional[str] = None,
        folder: Optional[str] = None,
        show_previous_versions: bool = False,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 0,
        page_size: int = 20,
    ) -> dict:
        """Get a filtered, paginated list of documents from the Zepth Core document register.

        Call get_core_doc_config first to resolve type/discipline/status/level names to IDs.

        Args:
            project_id: The Zepth Core project ID
            search: Free-text search across document_no and title
            type_id: Filter by document type ID (from get_core_doc_config)
            discipline_id: Filter by discipline ID (from get_core_doc_config)
            status_id: Filter by status ID (from get_core_doc_config)
            level_id: Filter by level ID (from get_core_doc_config)
            location_id: Filter by location ID
            stage: Filter by stage name (e.g. 'Concept Design', 'Issue for Construction')
            folder: Folder to list — 'register' (default) or 'temp'
            show_previous_versions: Include older revisions (default False)
            date_from: ISO date string (YYYY-MM-DD) — only documents created on/after
            date_to: ISO date string (YYYY-MM-DD) — only documents created on/before
            page: Page number starting at 0 (default 0)
            page_size: Results per page, max 100 (default 20)
        """
        pid = int(project_id)
        body: dict = {
            **_auth_body(),
            "project_id": pid,
            "folder": folder or "register",
            "show_previous_versions": show_previous_versions,
            "page": page,
            "page_size": page_size,
        }
        if search:
            body["search"] = search
        if type_id is not None:
            body["type_id"] = type_id
        if discipline_id is not None:
            body["discipline_id"] = discipline_id
        if status_id is not None:
            body["status_id"] = status_id
        if level_id is not None:
            body["level_id"] = level_id
        if location_id is not None:
            body["location_id"] = location_id
        if stage:
            body["stage"] = stage

        raw = safe_request(
            "POST", f"{_base}/documents/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core documents",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list documents"}

        docs = _data(raw, [])
        total = raw.get("total", len(docs)) if isinstance(raw, dict) else len(docs)

        cleaned = []
        for d in (docs if isinstance(docs, list) else []):
            cleaned.append({
                "id": d.get("id"),
                "document_no": d.get("document_no", ""),
                "title": d.get("title", ""),
                "revision": d.get("revision", ""),
                "version": d.get("version"),
                "stage": d.get("stage", ""),
                "type": (d.get("doc_types") or {}).get("name", ""),
                "sub_type": (d.get("doc_sub_types") or {}).get("name", ""),
                "discipline": (d.get("doc_disciplines") or {}).get("name", ""),
                "status": (d.get("doc_statuses") or {}).get("name", ""),
                "level": (d.get("doc_levels") or {}).get("name", ""),
                "location": (d.get("project_locations") or {}).get("name", ""),
                "confidential": d.get("confidential", False),
                "created_by": _user_name(d.get("users")),
                "created_at": d.get("created_at", ""),
                "updated_at": d.get("updated_at", ""),
                "file_url": d.get("file_url", ""),
                "file_name": d.get("file_name", ""),
            })

        # Client-side date filtering (Zepth Core API has no native date params)
        if date_from or date_to:
            from_dt = _parse_dt(date_from)
            to_dt = _parse_dt(date_to, end_of_day=True)
            if date_from and from_dt is None:
                return {"error": f"Invalid date_from: {date_from!r}. Use YYYY-MM-DD.", "documents": [], "total": 0}
            if date_to and to_dt is None:
                return {"error": f"Invalid date_to: {date_to!r}. Use YYYY-MM-DD.", "documents": [], "total": 0}
            cleaned = [d for d in cleaned if _in_date_range(d["created_at"], from_dt, to_dt)]
            total = len(cleaned)

        return {"total": total, "page": page, "page_size": page_size, "documents": cleaned}

    # ── Tool 3 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_document_detail(project_id: str, document_id: str) -> dict:
        """Get full details for a single document including version history and activity log.

        Args:
            project_id: The Zepth Core project ID (e.g., '2')
            document_id: Document identifier — can be the numeric ID (e.g. '42'),
                         the document number (e.g. 'DOC-001'), or a title/search term.
                         The tool resolves it automatically.
        """
        pid = int(project_id)
        doc_id = int(document_id) if document_id.isdigit() else _resolve_core_doc_id(pid, document_id)

        raw = safe_request(
            "POST", f"{_base}/documents/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": doc_id},
            context="fetching core document details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch document"}

        payload = raw.get("data") if isinstance(raw, dict) else raw
        if isinstance(payload, list) and payload:
            payload = payload[0]
        doc = payload if isinstance(payload, dict) else {}

        return {
            "id": doc.get("id"),
            "document_no": doc.get("document_no", ""),
            "title": doc.get("title", ""),
            "revision": doc.get("revision", ""),
            "version": doc.get("version"),
            "stage": doc.get("stage", ""),
            "type": (doc.get("doc_types") or {}).get("name", ""),
            "sub_type": (doc.get("doc_sub_types") or {}).get("name", ""),
            "discipline": (doc.get("doc_disciplines") or {}).get("name", ""),
            "status": (doc.get("doc_statuses") or {}).get("name", ""),
            "level": (doc.get("doc_levels") or {}).get("name", ""),
            "location": (doc.get("project_locations") or {}).get("name", ""),
            "confidential": doc.get("confidential", False),
            "created_by": _user_name(doc.get("users")),
            "created_at": doc.get("created_at", ""),
            "updated_at": doc.get("updated_at", ""),
            "file_url": doc.get("file_url", ""),
            "file_name": doc.get("file_name", ""),
            "versions": [
                {
                    "version": v.get("version"),
                    "revision": v.get("revision", ""),
                    "title": v.get("title", ""),
                    "change_description": v.get("change_description", ""),
                    "file_name": v.get("file_name", ""),
                    "created_at": v.get("created_at", ""),
                }
                for v in (doc.get("document_versions") or [])
            ],
            "activity_log": [
                {
                    "action": a.get("action", ""),
                    "details": a.get("details", ""),
                    "performed_by": _user_name(a.get("users")),
                    "created_at": a.get("created_at", ""),
                }
                for a in (doc.get("document_activity_log") or [])
            ],
        }

    # ── Tool 4 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_transmittals_by_document(project_id: str, document_id: str) -> dict:
        """Get all transmittals that include a specific document.

        Shows every time this document was formally transmitted, to whom,
        the purpose, and the distribution status.

        Args:
            project_id: The Zepth Core project ID (e.g., '2')
            document_id: Document identifier — can be the numeric ID (e.g. '42'),
                         the document number (e.g. 'DOC-001'), or a title/search term.
                         The tool resolves it automatically.
        """
        pid = int(project_id)
        doc_id = int(document_id) if document_id.isdigit() else _resolve_core_doc_id(pid, document_id)

        raw = safe_request(
            "POST", f"{_base}/transmittals/by-document",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "document_id": doc_id},
            context="fetching transmittals by document",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch transmittals"}

        items = _data(raw, [])
        transmittals = []
        for t in (items if isinstance(items, list) else []):
            transmittals.append({
                "id": t.get("id"),
                "reference_no": t.get("reference_no", ""),
                "subject": t.get("subject", ""),
                "status": t.get("status", ""),
                "purpose": (t.get("doc_transmittal_purposes") or {}).get("name", ""),
                "created_by": _user_name(t.get("users")),
                "created_at": t.get("created_at", ""),
                "recipients": [
                    {
                        "type": r.get("recipient_type", ""),
                        "name": _user_name(r.get("users")),
                    }
                    for r in (t.get("transmittal_recipients") or [])
                ],
                "distributions": [
                    {
                        "sent_by": _user_name(d.get("users")),
                        "sent_at": d.get("sent_at", ""),
                    }
                    for d in (t.get("transmittal_distributions") or [])
                ],
            })

        return {"total": len(transmittals), "transmittals": transmittals}

    # ── Tool 5 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_transmittal_list(
        project_id: str,
        tab: Optional[str] = None,
        search: Optional[str] = None,
        subject: Optional[str] = None,
        purpose_id: Optional[int] = None,
        document_no: Optional[str] = None,
        page: int = 0,
        page_size: int = 20,
    ) -> dict:
        """List transmittals for a project with optional filters.

        Use this when the user asks about project transmittals in general
        (e.g. "show all transmittals", "find transmittals about X").
        Use get_core_transmittals_by_document when asking about a specific document.

        Args:
            project_id: The Zepth Core project ID
            tab: Filter by tab — 'sent', 'received', or None for all
            search: Free-text search across reference_no and subject
            subject: Filter by subject text
            purpose_id: Filter by transmittal purpose ID (from get_core_doc_config)
            document_no: Filter transmittals containing a specific document number
            page: Page number starting at 0 (default 0)
            page_size: Results per page, max 100 (default 20)
        """
        pid = int(project_id)
        body: dict = {
            **_auth_body(),
            "project_id": pid,
            "page": page,
            "page_size": page_size,
        }
        if tab:
            body["tab"] = tab
        if search:
            body["search"] = search
        if subject:
            body["subject"] = subject
        if purpose_id is not None:
            body["purpose_id"] = purpose_id
        if document_no:
            body["document_no"] = document_no

        raw = safe_request(
            "POST", f"{_base}/transmittals/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core transmittals",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list transmittals"}

        items = _data(raw, [])
        total = raw.get("total", len(items)) if isinstance(raw, dict) else len(items)

        transmittals = []
        for t in (items if isinstance(items, list) else []):
            transmittals.append({
                "id": t.get("id"),
                "reference_no": t.get("reference_no", ""),
                "subject": t.get("subject", ""),
                "status": t.get("status", ""),
                "purpose": (t.get("doc_transmittal_purposes") or {}).get("name", ""),
                "created_by": _user_name(t.get("users")),
                "created_at": t.get("created_at", ""),
                "document_count": len(t.get("transmittal_documents") or []),
                "recipient_count": len(t.get("transmittal_recipients") or []),
            })

        return {"total": total, "page": page, "page_size": page_size, "transmittals": transmittals}

    # ── Tool 6 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_project_members(project_id: str) -> dict:
        """Get all members of a project with their roles and permissions.

        Use when the user asks about the team, mentions a person by name,
        or needs to resolve a name to a user ID before filtering documents.

        Args:
            project_id: The Zepth Core project ID (e.g., '2')
        """
        pid = int(project_id)
        raw = safe_request(
            "POST", f"{_base}/roles/getProjectMembers",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "project_id": pid},
            context="fetching core project members",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch project members"}

        items = _data(raw, [])
        members = []
        for m in (items if isinstance(items, list) else []):
            members.append({
                "user_id": m.get("user_id"),
                "name": f"{m.get('first_name', '')} {m.get('last_name', '')}".strip(),
                "email": m.get("email", ""),
                "role": (m.get("role") or {}).get("name", ""),
                "is_admin": (m.get("role") or {}).get("is_admin", False),
            })

        return {"total": len(members), "members": members}

    # ── Tool 7 ────────────────────────────────────────────────────────────────
    @tool
    def get_core_document_stats(
        project_id: str,
        group_by: str = "discipline",
        status_id: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> dict:
        """Get aggregate document counts grouped by a field.

        Use for questions like "how many documents per discipline?", "status breakdown",
        "how many approved drawings?", "breakdown by stage", "trend this month".
        Faster than paginating all documents for discipline/status/type groups.

        Args:
            project_id: The Zepth Core project ID
            group_by: Field to group by — 'discipline', 'status', 'type', or 'stage'
            status_id: Optional status ID to cross-tabulate (count within each group
                       that also has this status). Get IDs from get_core_doc_config.
                       Not applicable when group_by='status'.
            date_from: ISO date string (YYYY-MM-DD) — only count docs created on/after
            date_to: ISO date string (YYYY-MM-DD) — only count docs created on/before
        """
        pid = int(project_id)

        # Ensure config is loaded
        if pid not in _config_cache:
            get_core_doc_config.invoke(project_id)

        config = _config_cache.get(pid, {})

        valid_groups = {"discipline", "status", "type", "stage"}
        if group_by not in valid_groups:
            return {"error": f"Invalid group_by: {group_by!r}. Use one of: discipline, status, type, stage."}

        from_dt = _parse_dt(date_from)
        to_dt = _parse_dt(date_to, end_of_day=True)
        needs_paginated_path = group_by == "stage" or bool(date_from or date_to)

        headers = auth.get_auth_headers()
        base_body = {
            **_auth_body(),
            "project_id": pid,
            "folder": "register",
            "page": 0,
            "page_size": 1,
        }

        if needs_paginated_path:
            # ── Paginated path: fetch all docs, aggregate client-side ──────────
            all_docs = _paginate_all_docs(pid, {
                **_auth_body(),
                "project_id": pid,
                "folder": "register",
            })

            # Map group_by to raw API field names in the document dict
            raw_field_map = {
                "discipline": lambda d: (d.get("doc_disciplines") or {}).get("name", ""),
                "status": lambda d: (d.get("doc_statuses") or {}).get("name", ""),
                "type": lambda d: (d.get("doc_types") or {}).get("name", ""),
                "stage": lambda d: d.get("stage", "") or "Unknown",
            }
            get_label = raw_field_map[group_by]

            # Status cross-tabulation lookup (by status name from config)
            cross_status_name = ""
            if status_id is not None and group_by != "status":
                for s in config.get("statuses", []):
                    if s.get("id") == status_id:
                        cross_status_name = s.get("name", "")
                        break

            group_counts: Counter = Counter()
            filtered_counts: Counter = Counter()

            for doc in all_docs:
                if not _in_date_range(doc.get("created_at", ""), from_dt, to_dt):
                    continue
                label = get_label(doc) or "Unknown"
                group_counts[label] += 1
                if cross_status_name:
                    doc_status = (doc.get("doc_statuses") or {}).get("name", "")
                    if doc_status == cross_status_name:
                        filtered_counts[label] += 1

            groups: dict[str, dict] = {}
            for label, total in group_counts.most_common():
                entry: dict = {"total": total}
                if cross_status_name:
                    entry["filtered_count"] = filtered_counts.get(label, 0)
                groups[label] = entry

            result: dict = {"group_by": group_by, "project_id": pid, "groups": groups}
            if date_from or date_to:
                result["date_range"] = {"from": date_from, "to": date_to}
                result["total_docs_scanned"] = len(all_docs)
            return result

        # ── Fast path: one lightweight request per config option ─────────────
        group_map = {
            "discipline": ("disciplines", "discipline_id"),
            "status": ("statuses", "status_id"),
            "type": ("types", "type_id"),
        }
        config_key, filter_key = group_map[group_by]
        options = config.get(config_key, [])
        if not options:
            return {"error": f"No {group_by} options found in project config. Call get_core_doc_config first."}

        # Get grand total (no filter) so we can compute unassigned docs
        total_raw = safe_request(
            "POST", f"{_base}/documents/list",
            headers=headers,
            json=base_body,
            context="counting total documents",
        )
        grand_total = 0
        if isinstance(total_raw, dict) and not _is_error(total_raw):
            grand_total = total_raw.get("total", 0)

        groups = {}
        assigned_total = 0
        for opt in options:
            label = opt.get("name", "") or opt.get("code", "")
            opt_id = opt.get("id")
            if not label or opt_id is None:
                continue

            body = {**base_body, filter_key: opt_id}
            raw = safe_request(
                "POST", f"{_base}/documents/list",
                headers=headers,
                json=body,
                context=f"counting docs for {group_by}={label}",
            )
            count = 0
            if isinstance(raw, dict) and not _is_error(raw):
                count = raw.get("total", 0)

            entry = {"total": count}
            assigned_total += count

            if status_id is not None and filter_key != "status_id":
                cross_body = {**body, "status_id": status_id}
                cross_raw = safe_request(
                    "POST", f"{_base}/documents/list",
                    headers=headers,
                    json=cross_body,
                    context=f"cross-tabulating status for {group_by}={label}",
                )
                if isinstance(cross_raw, dict) and not _is_error(cross_raw):
                    entry["filtered_count"] = cross_raw.get("total", 0)

            groups[label] = entry

        # Documents with no assigned value (e.g. status_id = null) appear in no group
        unassigned = grand_total - assigned_total
        if unassigned > 0:
            groups["Unassigned"] = {"total": unassigned}

        return {
            "group_by": group_by,
            "project_id": pid,
            "grand_total": grand_total,
            "groups": groups,
        }

    return [
        get_core_doc_config,
        get_core_documents,
        get_core_document_detail,
        get_core_transmittals_by_document,
        get_core_transmittal_list,
        get_core_project_members,
        get_core_document_stats,
    ]
