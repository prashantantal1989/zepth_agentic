"""LangChain tool definitions for the Document Register Agent.

Factory function returns 4 @tool functions that query Zepth Document Register APIs.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from langchain_core.tools import tool

from backend.tools.middleware import (
    build_filter_request,
    transform_filter_response,
    transform_index_response,
    transform_company_users,
    transform_audit_logs,
    transform_register_list,
)

logger = logging.getLogger(__name__)

# Module-level schema cache: {project_id: clean_schema_dict}
_schema_cache: dict[int, dict] = {}

# Shared httpx timeout for slow Zepth APIs
_TIMEOUT = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0)


def create_doc_tools(auth, base_url: str, **kwargs) -> list:
    """Create and return the 7 document register tools bound to *auth* and *base_url*."""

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
            "filter_type": "",
            "advanced_search_text": "",
            "document_no": "",
            "name": "",
            "revision": "",
            "type": [],
            "discipline": [],
            "status": [],
            "stage": [],
            "get_previous_check": 0,
            "token": token,
        }

        # 1) Try exact document_no match
        body = {**base_body, "document_no": identifier}
        resp = httpx.post(
            f"{base_url}/document-register/filterDocs",
            headers=headers, json=body, timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        docs = transform_filter_response(resp.json())["documents"]
        if docs:
            return docs[0]["id"]

        # 2) Fall back to free-text search
        body = {**base_body, "advanced_search_text": identifier}
        resp = httpx.post(
            f"{base_url}/document-register/filterDocs",
            headers=headers, json=body, timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        docs = transform_filter_response(resp.json())["documents"]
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
        resp = httpx.post(
            f"{base_url}/document-register/index",
            headers=headers,
            json={"project_id": pid, "user_id": auth.user_id},
            timeout=_TIMEOUT,
        )
        
        resp.raise_for_status()
        clean = transform_index_response(resp.json())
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
            date_from: ISO date string to filter docs created after this date
            date_to: ISO date string to filter docs created before this date
            search: Free text search across document fields
            page: Page number (starts at 1)
            limit: Results per page (10, 25, or 50)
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
        )
        
       
        headers = auth.get_auth_headers()
        resp = httpx.post(
            f"{base_url}/document-register/filterDocs",
            headers=headers,
            json=body,
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        result = transform_filter_response(resp.json())

        # Client-side date filtering (Zepth API has no native date params)
        if date_from or date_to:
            filtered = []
            for doc in result["documents"]:
                created = doc.get("created_at", "")
                if not created:
                    continue
                try:
                    doc_dt = datetime.fromisoformat(created)
                except ValueError:
                    continue
                if date_from:
                    from_dt = datetime.fromisoformat(date_from).replace(tzinfo=timezone.utc)
                    if doc_dt < from_dt:
                        continue
                if date_to:
                    to_dt = datetime.fromisoformat(date_to).replace(tzinfo=timezone.utc)
                    if doc_dt > to_dt:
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
        resp = httpx.post(
            f"{base_url}/document-register/details",
            headers=headers,
            json={
                "document_id": doc_id,
                "project_id": pid,
                "user_id": auth.user_id,
            },
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, dict) and "data" in data:
            return data["data"]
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
        resp = httpx.get(
            f"{base_url}/document-register/{doc_id}/transmittal-history",
            headers=headers,
            params={"project_id": pid},
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, dict) and "data" in data:
            return data["data"]
        return data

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
        resp = httpx.post(
            f"{base_url}/document-register/getcompanyusers",
            headers=headers,
            json={
                "project_id": pid,
                "user_id": auth.user_id,
                "term": search_term,
            },
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        return transform_company_users(resp.json())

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
        resp = httpx.post(
            f"{base_url}/document-register/auditLogs",
            headers=headers,
            json={
                "document_id": doc_id,
                "project_id": pid,
                "user_id": auth.user_id,
            },
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        return transform_audit_logs(resp.json())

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
        resp = httpx.post(
            f"{base_url}/document-register/getProjectDocumentRegisterList",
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
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        return transform_register_list(resp.json())

    return [get_doc_schema, get_documents, get_doc_detail, get_doc_transmittal_history,
            get_company_users, get_audit_logs, get_document_register_list]
