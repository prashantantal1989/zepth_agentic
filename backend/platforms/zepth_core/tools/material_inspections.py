"""Zepth Core Material Inspections tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_material_inspections_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_material_inspections agent."""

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
    def get_core_material_inspections_list(
        project_id: str,
        status: Optional[str] = None,
        material_type_id: Optional[int] = None,
        inspected_by: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """List material inspections for a project with optional filters.

        Args:
            project_id: The project ID
            status: Filter by status — 'pass' / 'fail' / 'pending'
            material_type_id: Filter by material type ID
            inspected_by: Filter by inspector user ID
            date_from: Start date YYYY-MM-DD
            date_to: End date YYYY-MM-DD
            page: Page number (1-based). Default: 1
            page_size: Items per page. Default: 20.
        """
        pid = int(project_id)
        body: dict = {**_auth_body(), "project_id": pid, "page": page, "page_size": page_size}
        if status:
            body["status"] = status
        if material_type_id is not None:
            body["material_type_id"] = material_type_id
        if inspected_by is not None:
            body["inspected_by"] = inspected_by
        if date_from:
            body["date_from"] = date_from
        if date_to:
            body["date_to"] = date_to

        raw = safe_request(
            "POST", f"{_base}/material-inspections/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core material inspections",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list material inspections"}

        data_obj = _data(raw, {})
        items = data_obj.get("records", []) if isinstance(data_obj, dict) else []
        total = data_obj.get("total", 0) if isinstance(data_obj, dict) else 0

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "inspection_number": r.get("inspection_number", ""),
                "material": r.get("material", ""),
                "quantity": r.get("quantity"),
                "unit": r.get("unit", ""),
                "status": r.get("status", ""),
                "inspected_by": r.get("inspected_by", ""),
                "inspection_date": r.get("inspection_date", ""),
            })

        return {"total": total, "page": page, "page_size": page_size, "material_inspections": records}

    @tool
    def get_core_material_inspection_detail(inspection_id: str) -> dict:
        """Get full details for a single material inspection including fail reason.

        Args:
            inspection_id: Numeric material inspection ID
        """
        rid = int(inspection_id)
        raw = safe_request(
            "POST", f"{_base}/material-inspections/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core material inspection details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch material inspection"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        inspected_by = r.get("inspected_by") or {}
        inspected_by_name = inspected_by.get("name", "") if isinstance(inspected_by, dict) else str(inspected_by)

        return {
            "id": r.get("id"),
            "inspection_number": r.get("inspection_number", ""),
            "material": r.get("material", ""),
            "quantity": r.get("quantity"),
            "unit": r.get("unit", ""),
            "supplier": r.get("supplier", ""),
            "batch_number": r.get("batch_number", ""),
            "status": r.get("status", ""),
            "fail_reason": r.get("fail_reason", ""),
            "inspected_by": inspected_by_name,
            "inspection_date": r.get("inspection_date", ""),
            "attachments": r.get("attachments", []),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_material_inspections_list, get_core_material_inspection_detail]
