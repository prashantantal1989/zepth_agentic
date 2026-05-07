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

    def _photo_record(r: dict) -> dict:
        """Normalize a photo row from the Express API into the shape the
        frontend gallery card consumes. Keep signed_url verbatim — it expires."""
        if not isinstance(r, dict):
            return {}
        return {
            "id": r.get("id"),
            "photo_name": r.get("photo_name") or r.get("title") or "",
            "signed_url": r.get("signed_url") or r.get("url") or "",
            "doc_url": r.get("doc_url") or "",
            "caption": r.get("caption", ""),
            "photo_category": r.get("photo_category", ""),
            "photographer_name": r.get("photographer_name", ""),
            "photo_date": r.get("photo_date") or r.get("uploaded_on") or "",
            "folder_id": r.get("folder_id"),
            "size": r.get("size"),
        }

    def _folder_record(r: dict) -> dict:
        if not isinstance(r, dict):
            return {}
        return {
            "id": r.get("id"),
            "folder_name": r.get("folder_name", ""),
            "photo_count": r.get("photo_count", 0),
            "recent_image": r.get("recent_image", ""),
            "is_project_folder": r.get("is_project_folder", False),
        }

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

    @tool
    def get_core_site_photo_folders(project_id: str) -> dict:
        """List photo folders for a project, with photo counts.

        USE THIS TOOL when the user asks about folders, albums, or how the
        photos are organized — e.g. "list folders", "how many folders",
        "show all albums". Returns a folder_list_artifact that the UI renders
        as clickable folder cards with photo counts.

        Args:
            project_id: The project ID
        """
        pid = int(project_id)
        raw = safe_request(
            "POST", f"{_base}/photos/listFoldersByProjectId",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "project_id": pid},
            context="listing core site photo folders",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list photo folders"}

        items = _data(raw, [])
        folders = [_folder_record(r) for r in items] if isinstance(items, list) else []
        total_photos = sum(int(f.get("photo_count") or 0) for f in folders)

        return {
            "type": "folder_list_artifact",
            "project_id": pid,
            "total_folders": len(folders),
            "total_photos_in_folders": total_photos,
            "folders": folders,
        }

    @tool
    def get_core_site_photos_gallery(
        project_id: str,
        folder_id: Optional[int] = None,
        limit: int = 24,
    ) -> dict:
        """Fetch site photos with signed URLs ready to display as thumbnails.

        USE THIS TOOL when the user asks to *see* photos — e.g. "show photos",
        "list photos", "show pics in <folder>", "how many photos do we have".
        Returns a photo_gallery_artifact that the UI renders as a clickable
        thumbnail grid. Click on a thumbnail opens the full-size image viewer.

        For analytical / numerical-only questions where the user does NOT need
        to see images, prefer get_core_site_photos_list instead.

        Args:
            project_id: The project ID
            folder_id: Optional folder/album ID to scope to one folder
            limit: Max thumbnails to render (default 24, hard cap 60)
        """
        pid = int(project_id)
        capped = max(1, min(int(limit or 24), 60))
        body: dict = {**_auth_body(), "project_id": pid}
        if folder_id is not None:
            body["folder_id"] = int(folder_id)

        raw = safe_request(
            "POST", f"{_base}/photos/listPhotosByProjectId",
            headers=auth.get_auth_headers(),
            json=body,
            context="fetching core site photos gallery",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch photos"}

        items = _data(raw, [])
        if not isinstance(items, list):
            items = []

        # If folder_id was passed, the Express API may not filter — do it client-side.
        if folder_id is not None:
            items = [r for r in items if isinstance(r, dict) and r.get("folder_id") == int(folder_id)]

        all_records = [_photo_record(r) for r in items]
        records = all_records[:capped]

        return {
            "type": "photo_gallery_artifact",
            "project_id": pid,
            "folder_id": folder_id,
            "total_photos": len(all_records),
            "shown": len(records),
            "photos": records,
        }

    return [
        get_core_site_photos_list,
        get_core_site_photo_detail,
        get_core_site_photo_folders,
        get_core_site_photos_gallery,
    ]
