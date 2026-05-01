"""Zepth Core Site Photos tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_site_photos_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_site_photos agent."""

    _base = base_url.rstrip("/")

    def _auth_body() -> dict:
        return {"token": auth.get_valid_token(), "user_id": str(auth.user_id)}

    def _is_error(raw) -> bool:
        if not isinstance(raw, dict):
            return False
        return "error" in raw or raw.get("status") == "error" or raw.get("status") is False

    def _data(raw, default):
        if isinstance(raw, dict) and "data" in raw:
            return raw["data"]
        return default

    @tool
    def get_core_site_photos_list(
        project_id: str,
        album_id: Optional[int] = None,
        uploaded_by: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 0,
        page_size: int = 20,
    ) -> dict:
        """List site photos for a project with optional filters.

        Args:
            project_id: The project ID
            album_id: Filter by album/category ID
            uploaded_by: Filter by uploader user ID
            date_from: Start date YYYY-MM-DD
            date_to: End date YYYY-MM-DD
            page: Page number (1-based). Default: 1
            page_size: Items per page. Default: 20.
        """
        pid = int(project_id)
        body: dict = {**_auth_body(), "project_id": pid, "page": page, "page_size": page_size}
        if album_id is not None:
            body["album_id"] = album_id
        if uploaded_by is not None:
            body["uploaded_by"] = uploaded_by
        if date_from:
            body["date_from"] = date_from
        if date_to:
            body["date_to"] = date_to

        raw = safe_request(
            "POST", f"{_base}/photos/listPhotosByProjectId",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core site photos",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list site photos"}

        # API returns: { "data": [...], "total": N }
        items = raw.get("data", []) if isinstance(raw, dict) else []
        total = raw.get("total", len(items) if isinstance(items, list) else 0)

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "title": r.get("title", ""),
                "album": r.get("album", ""),
                "url": r.get("url", ""),
                "uploaded_by": r.get("uploaded_by", ""),
                "upload_date": r.get("upload_date", ""),
                "location": r.get("location", ""),
            })

        return {"total": total, "page": page, "page_size": page_size, "site_photos": records}

    @tool
    def get_core_site_photo_detail(photo_id: str) -> dict:
        """Get full details for a single site photo including tags.

        Args:
            photo_id: Numeric photo ID
        """
        rid = int(photo_id)
        raw = safe_request(
            "POST", f"{_base}/photos/listPhotosByProjectId",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "photo_id": rid},
            context="fetching core site photo details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch site photo"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        uploaded_by = r.get("uploaded_by") or {}
        uploaded_by_name = uploaded_by.get("name", "") if isinstance(uploaded_by, dict) else str(uploaded_by)

        return {
            "id": r.get("id"),
            "title": r.get("title", ""),
            "description": r.get("description", ""),
            "album": r.get("album", ""),
            "url": r.get("url", ""),
            "uploaded_by": uploaded_by_name,
            "upload_date": r.get("upload_date", ""),
            "location": r.get("location", ""),
            "tags": r.get("tags", []),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_site_photos_list, get_core_site_photo_detail]
