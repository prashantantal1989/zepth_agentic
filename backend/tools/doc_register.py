"""LangChain tool definitions for the Document Register Agent.

Factory function returns 4 @tool functions that query Zepth Document Register APIs.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from langchain_core.tools import tool

from backend.config import get_settings
from backend.tools.http_client import safe_request, EXTENDED_TIMEOUT
from backend.tools.middleware import (
    build_filter_request,
    build_count_request,
    transform_filter_response,
    transform_index_response,
    transform_company_users,
    transform_audit_logs,
    transform_register_list,
)

logger = logging.getLogger(__name__)

# Module-level schema cache: {project_id: clean_schema_dict}
_schema_cache: dict[int, dict] = {}


def create_doc_tools(auth, base_url: str, **kwargs) -> list:
    """Create and return the 7 document register tools bound to *auth* and *base_url*."""

    def _full_doc_url(project_id: int, doc_url: str) -> str:
        if not doc_url:
            return ""
        cdn = get_settings().zepth_cdn_url.rstrip("/")
        return f"{cdn}/doc_mgmt/{project_id}/docs/{doc_url}"

    def _resolve_doc_id(project_id: int, identifier: str) -> int:
        """Resolve a doc number, title, or search term to a numeric document ID."""
        headers = auth.get_auth_headers()
        token = auth.get_valid_token()
        base_body = {
            "project_id": project_id,
            "user_id": str(auth.user_id),
            "page": 1,
            "length": 10,
            "sort_column_idx": None,
            "sort_by": "desc",
            "filter_type": "register",
            "get_previous_check": 0,
            "token": token,
        }

        # 1) Try exact document_no match
        body = {**base_body, "document_no": identifier}
        raw = safe_request(
            "POST", f"{base_url}/document-register/filterDocs",
            headers=headers, json=body, context="resolving document ID",
        )
        if not isinstance(raw, dict) or "error" not in raw:
            docs = transform_filter_response(raw)["documents"]
            if docs:
                return docs[0]["id"]

        # 2) Fall back to free-text search
        body = {**base_body, "advanced_search_text": identifier}
        raw = safe_request(
            "POST", f"{base_url}/document-register/filterDocs",
            headers=headers, json=body, context="resolving document ID",
        )
        if not isinstance(raw, dict) or "error" not in raw:
            docs = transform_filter_response(raw)["documents"]
            if docs:
                return docs[0]["id"]

        raise ValueError(f"No document found matching '{identifier}' in project {project_id}")

    @tool
    def get_doc_schema(project_id: str) -> dict:
        """Get the document register schema and filter options for a project.

        Returns total document count, temp folder count, and all valid
        filter values (document types, stages, disciplines, statuses).
        Call this first to understand what filters are available.

        Args:
            project_id: The Zepth project ID (e.g., '249')
        """
        pid = int(project_id)
        if pid in _schema_cache:
            return _schema_cache[pid]

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/document-register/index",
            headers=headers,
            json={"project_id": pid, "user_id": auth.user_id},
            context="fetching doc register schema",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        clean = transform_index_response(raw)
        _schema_cache[pid] = clean
        return clean

    @tool
    def get_documents(
        project_id: str,
        status: Optional[str] = None,
        discipline: Optional[str] = None,
        doc_type: Optional[str] = None,
        stage: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        limit: int = 50,
        created_by_user_id: Optional[int] = None,
    ) -> dict:
        """Get filtered list of documents from the register.

        Use filters to narrow results. Multiple filters are AND-combined.
        For status, use exact alias values like 'A - Approved', 'D - Rejected',
        'Issued For Review', 'Forwarded To Reviewer'.
        For discipline, use the code like 'ST' for Structure, 'AR' for Architecture.
        For doc_type, use code like 'DD' for Detailed Design Drawing.
        For stage, use name like 'Concept Design', 'Issue for Construction'.

        Args:
            project_id: The Zepth project ID
            status: Review status filter (alias or name)
            discipline: Discipline filter (code or name)
            doc_type: Document type filter (code or name)
            stage: Stage filter (name)
            date_from: ISO date string (YYYY-MM-DD) to filter docs created on/after this date
            date_to: ISO date string (YYYY-MM-DD) to filter docs created on/before this date
            search: Free text search across document fields
            page: Page number (starts at 1)
            limit: Results per page (default 50)
            created_by_user_id: Filter by the user ID who created the document
        """
        pid = int(project_id)

        # Ensure schema is cached
        if pid not in _schema_cache:
            get_doc_schema.invoke(project_id)

        schema = _schema_cache[pid]
        token = auth.get_valid_token()

        body = build_filter_request(
            project_id=pid,
            user_id=auth.user_id,
            token=token,
            schema_cache=schema,
            status=status,
            discipline=discipline,
            doc_type=doc_type,
            stage=stage,
            search=search,
            page=page,
            limit=limit,
            date_from=date_from,
            date_to=date_to,
            created_by_user_id=created_by_user_id,
        )

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/document-register/filterDocs",
            headers=headers, json=body, context="filtering documents",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        result = transform_filter_response(raw)

        # Attach full CDN download URL per document
        for d in result["documents"]:
            d["file_url"] = _full_doc_url(pid, d.get("doc_url", ""))

        # Client-side date filtering (Zepth API has no native date params)
        if date_from or date_to:
            from_dt = None
            to_dt = None
            try:
                if date_from:
                    from_dt = datetime.fromisoformat(date_from).replace(tzinfo=timezone.utc)
            except ValueError:
                return {"error": f"Invalid date_from value: {date_from!r}. Use YYYY-MM-DD format with a valid calendar date.", "documents": [], "total": 0}
            try:
                if date_to:
                    to_dt = datetime.fromisoformat(date_to).replace(
                        hour=23, minute=59, second=59, tzinfo=timezone.utc,
                    )
            except ValueError:
                return {"error": f"Invalid date_to value: {date_to!r}. Use YYYY-MM-DD format with a valid calendar date.", "documents": [], "total": 0}

            filtered = []
            for doc in result["documents"]:
                created = doc.get("created_at", "")
                if not created:
                    continue
                try:
                    doc_dt = datetime.fromisoformat(created)
                    if doc_dt.tzinfo is None:
                        doc_dt = doc_dt.replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
                if from_dt and doc_dt < from_dt:
                    continue
                if to_dt and doc_dt > to_dt:
                    continue
                filtered.append(doc)
            result["documents"] = filtered
            result["total"] = len(filtered)

        return result

    @tool
    def get_doc_detail(project_id: str, document_id: str) -> dict:
        """Get full details for a single document including review history,
        previous versions, related items, transmittal history, and audit log.

        Args:
            project_id: The Zepth project ID (numeric, e.g. '67')
            document_id: Document identifier — can be the numeric ID (e.g. '42'),
                         the document number (e.g. '201-ZTP-CON-00002'), or a
                         title/search term. The tool resolves it automatically.
        """
        pid = int(project_id)
        doc_id = int(document_id) if document_id.isdigit() else _resolve_doc_id(pid, document_id)

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/document-register/details",
            headers=headers,
            json={
                "document_id": doc_id,
                "project_id": pid,
                "user_id": auth.user_id,
            },
            context="fetching document details",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        data = raw["data"] if isinstance(raw, dict) and "data" in raw else raw
        if isinstance(data, dict):
            details_list = data.get("document_details") or []
            if details_list:
                first = details_list[0] or {}
                data["file_url"] = _full_doc_url(pid, first.get("doc_url", ""))
                data["file_name"] = first.get("doc_name", "")
        return data

    @tool
    def get_doc_transmittal_history(project_id: str, document_id: str) -> dict:
        """Get the transmittal history for a specific document.

        Shows every time this document was formally transmitted, to whom, and
        whether it was acknowledged.

        Args:
            project_id: The Zepth project ID (numeric, e.g. '67')
            document_id: Document identifier — can be the numeric ID (e.g. '42'),
                         the document number (e.g. '201-ZTP-CON-00002'), or a
                         title/search term. The tool resolves it automatically.
        """
        pid = int(project_id)
        doc_id = int(document_id) if document_id.isdigit() else _resolve_doc_id(pid, document_id)

        headers = auth.get_auth_headers()
        raw = safe_request(
            "GET", f"{base_url}/document-register/{doc_id}/transmittal-history",
            headers=headers,
            params={"project_id": pid},
            context="fetching transmittal history",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        if isinstance(raw, dict) and "data" in raw:
            return raw["data"]
        return raw

    @tool
    def get_company_users(project_id: str, search_term: str) -> dict:
        """Search for users on the project by name or email.

        Use when you need to find a specific person, resolve a name to a
        user ID, or look up who is available on the project.

        Args:
            project_id: The Zepth project ID (e.g., '249')
            search_term: Name or email fragment to search for (e.g., 'Jay')
        """
        pid = int(project_id)
        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/document-register/getcompanyusers",
            headers=headers,
            json={
                "project_id": pid,
                "user_id": auth.user_id,
                "term": search_term,
            },
            context="searching company users",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_company_users(raw)

    @tool
    def get_audit_logs(project_id: str, document_id: str) -> dict:
        """Get complete audit trail for a document including version history,
        transmittal records, cross-module links, and timestamped activity log.

        This is the richest endpoint for understanding a single document's
        full lifecycle: who did what, when, version changes, transmittal
        tracking, and related RFIs/submittals.

        Args:
            project_id: The Zepth project ID (numeric, e.g. '67')
            document_id: Document identifier — can be the numeric ID (e.g. '42'),
                         the document number (e.g. '201-ZTP-CON-00002'), or a
                         title/search term. The tool resolves it automatically.
        """
        pid = int(project_id)
        doc_id = int(document_id) if document_id.isdigit() else _resolve_doc_id(pid, document_id)

        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/document-register/auditLogs",
            headers=headers,
            json={
                "document_id": doc_id,
                "project_id": pid,
                "user_id": auth.user_id,
            },
            context="fetching audit logs",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_audit_logs(raw)

    @tool
    def get_document_register_list(
        project_id: str,
        page: int = 1,
        sort_by: str = "desc",
        zepth_module: Optional[str] = None,
        zepth_module_data_id: Optional[str] = None,
    ) -> dict:
        """Get the full project document register with pagination,
        confidentiality flags, version info, lock status, and cross-module links.

        Use for register-wide statistics (total counts, confidentiality ratios,
        locked docs, superseded docs), cross-module queries (docs linked to a
        specific submittal/RFI), and BIM status. Paginated at 50 docs per page.

        Args:
            project_id: The Zepth project ID (e.g., '249')
            page: Page number (starts at 1, default 1)
            sort_by: Sort order — 'desc' (newest first) or 'asc' (oldest first)
            zepth_module: Optional cross-module filter (e.g., 'submittal', 'rfi')
            zepth_module_data_id: Optional ID of the linked module record
        """
        pid = int(project_id)
        headers = auth.get_auth_headers()
        raw = safe_request(
            "POST", f"{base_url}/document-register/getProjectDocumentRegisterList",
            headers=headers,
            json={
                "project_id": pid,
                "user_id": auth.user_id,
                "page": page,
                "sort_column_idx": None,
                "sort_by": sort_by,
                "zepth_module": zepth_module,
                "zepth_module_data_id": zepth_module_data_id,
            },
            context="fetching document register list",
        )
        if isinstance(raw, dict) and "error" in raw:
            return raw
        return transform_register_list(raw)

    @tool
    def get_document_stats(
        project_id: str,
        group_by: str = "discipline",
        status_filter: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> dict:
        """Get aggregate document counts grouped by a field (discipline, status, type, stage).

        For large projects with thousands of documents, use this instead of
        get_documents to compute statistics like rejection rates, counts by
        discipline, or status breakdowns.

        Without date filters: uses server-side totals (fast, one lightweight
        API call per group value). Each call transfers only 1 record.
        With date filters: auto-paginates internally to count all matching
        records (slower, but accurate across the full dataset).

        Args:
            project_id: The Zepth project ID (e.g., '249')
            group_by: Field to group by — 'discipline', 'status', 'type', or 'stage'
            status_filter: Optional status to cross-tabulate (e.g., 'D - Rejected').
                When provided, each group also includes a filtered count.
            date_from: ISO date string (YYYY-MM-DD) — only count docs created on/after this date
            date_to: ISO date string (YYYY-MM-DD) — only count docs created on/before this date
        """
        pid = int(project_id)

        # Ensure schema is cached
        if pid not in _schema_cache:
            get_doc_schema.invoke(project_id)

        schema = _schema_cache.get(pid)
        if not schema:
            return {"error": "Could not load document register schema."}

        # Map group_by to the correct filter key and schema options
        group_map = {
            "discipline": ("disciplines", "discipline"),
            "status": ("statuses", "status"),
            "type": ("types", "doc_type"),
            "stage": ("stages", "stage"),
        }
        if group_by not in group_map:
            return {"error": f"Invalid group_by value: {group_by!r}. Use one of: discipline, status, type, stage."}

        filter_list_key, filter_param_key = group_map[group_by]
        options = schema.get("filters", {}).get(filter_list_key, [])
        if not options:
            return {"error": f"No {group_by} options found in schema."}

        headers = auth.get_auth_headers()
        token = auth.get_valid_token()

        needs_date_filter = bool(date_from or date_to)

        if not needs_date_filter:
            # ── Fast path: server-side totals via length=1 requests ──
            groups = {}
            for opt in options:
                name = opt.get("alias") or opt.get("name", "")
                code = opt.get("code", "")
                label = name or code

                # Build count-only request for this group value
                filter_kwargs = {filter_param_key: name}
                body = build_count_request(
                    project_id=pid,
                    user_id=auth.user_id,
                    token=token,
                    schema_cache=schema,
                    **filter_kwargs,
                )
                raw = safe_request(
                    "POST", f"{base_url}/document-register/filterDocs",
                    headers=headers, json=body,
                    context=f"counting docs for {group_by}={label}",
                )
                if isinstance(raw, dict) and "error" in raw:
                    groups[label] = {"total": 0, "error": raw["error"]}
                    continue

                total = raw.get("document_count", 0)
                entry: dict = {"total": total}

                # Cross-tabulation with status_filter
                if status_filter and filter_param_key != "status":
                    cross_kwargs = {filter_param_key: name, "status": status_filter}
                    cross_body = build_count_request(
                        project_id=pid,
                        user_id=auth.user_id,
                        token=token,
                        schema_cache=schema,
                        **cross_kwargs,
                    )
                    cross_raw = safe_request(
                        "POST", f"{base_url}/document-register/filterDocs",
                        headers=headers, json=cross_body,
                        context=f"counting {status_filter} for {group_by}={label}",
                    )
                    if isinstance(cross_raw, dict) and "error" not in cross_raw:
                        entry["filtered_count"] = cross_raw.get("document_count", 0)
                        entry["filter_applied"] = status_filter

                if code:
                    entry["code"] = code
                groups[label] = entry

            return {"group_by": group_by, "groups": groups}

        else:
            # ── Paginated path: date filtering requires fetching all docs ──
            from_dt = None
            to_dt = None
            if date_from:
                try:
                    from_dt = datetime.fromisoformat(date_from).replace(tzinfo=timezone.utc)
                except ValueError:
                    return {"error": f"Invalid date_from: {date_from!r}. Use YYYY-MM-DD."}
            if date_to:
                try:
                    to_dt = datetime.fromisoformat(date_to).replace(
                        hour=23, minute=59, second=59, tzinfo=timezone.utc,
                    )
                except ValueError:
                    return {"error": f"Invalid date_to: {date_to!r}. Use YYYY-MM-DD."}

            # Fetch all pages with larger page size
            page_size = 500
            base_body = build_filter_request(
                project_id=pid,
                user_id=auth.user_id,
                token=token,
                schema_cache=schema,
                page=1,
                limit=page_size,
            )

            # First page to get total_pages
            raw = safe_request(
                "POST", f"{base_url}/document-register/filterDocs",
                headers=headers, json=base_body,
                timeout=EXTENDED_TIMEOUT,
                context="paginating documents for stats",
            )
            if isinstance(raw, dict) and "error" in raw:
                return raw

            total_pages = raw.get("total_page_number", 1)
            all_docs = raw.get("data", [])

            # Fetch remaining pages
            for pg in range(2, total_pages + 1):
                page_body = {**base_body, "page": pg}
                page_raw = safe_request(
                    "POST", f"{base_url}/document-register/filterDocs",
                    headers=headers, json=page_body,
                    timeout=EXTENDED_TIMEOUT,
                    context=f"paginating documents page {pg}/{total_pages}",
                )
                if isinstance(page_raw, dict) and "error" in page_raw:
                    continue
                all_docs.extend(page_raw.get("data", []))

            # Client-side date + group aggregation
            from collections import Counter

            # Map group_by to raw API field names
            raw_field_map = {
                "discipline": "discipline",
                "status": "dc_status_value",
                "type": "doc_type",
                "stage": "status",
            }
            raw_field = raw_field_map[group_by]

            group_counts: Counter = Counter()
            filtered_counts: Counter = Counter()

            for doc in all_docs:
                created = doc.get("created_at", "") or doc.get("created_date", "")
                if not created:
                    continue
                try:
                    doc_dt = datetime.fromisoformat(str(created))
                    if doc_dt.tzinfo is None:
                        doc_dt = doc_dt.replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
                if from_dt and doc_dt < from_dt:
                    continue
                if to_dt and doc_dt > to_dt:
                    continue

                group_val = doc.get(raw_field, "") or "Unknown"
                group_counts[group_val] += 1

                if status_filter:
                    doc_status = doc.get("dc_status_value", doc.get("status_value", ""))
                    if doc_status and status_filter.lower() in doc_status.lower():
                        filtered_counts[group_val] += 1

            groups = {}
            for label, total in group_counts.most_common():
                entry = {"total": total}
                if status_filter:
                    entry["filtered_count"] = filtered_counts.get(label, 0)
                    entry["filter_applied"] = status_filter
                groups[label] = entry

            return {
                "group_by": group_by,
                "date_range": {"from": date_from, "to": date_to},
                "total_docs_scanned": len(all_docs),
                "groups": groups,
            }

    return [get_doc_schema, get_documents, get_doc_detail, get_doc_transmittal_history,
            get_company_users, get_audit_logs, get_document_register_list, get_document_stats]
