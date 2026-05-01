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
        page: int = 0,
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
            "GET", f"{_base}/material-inspections/list/{pid}",
            headers=auth.get_auth_headers(),
            context="listing core material inspections",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list material inspections"}

        # API returns: { "data": [...], "total": N }
        items = raw.get("data", []) if isinstance(raw, dict) else []
        total = raw.get("total", len(items) if isinstance(items, list) else 0)

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "internal_id": r.get("id"),
                "reference_number": r.get("reference_number", ""),
                "material": r.get("material_description", ""),
                "material_category": r.get("material_category", ""),
                "status": r.get("status", ""),
                "mir_status": r.get("mir_status", ""),
                "inspection_result": r.get("inspection_result", ""),
                "revision_no": r.get("revision_no", ""),
                "priority": r.get("priority", ""),
                "due_date": r.get("due_date"),
                "created_at": r.get("created_at", ""),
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
            "GET", f"{_base}/material-inspections/{rid}",
            headers=auth.get_auth_headers(),
            context="fetching core material inspection details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch material inspection"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        return {
            "id": r.get("id"),
            "reference_number": r.get("reference_number", ""),
            "material_description": r.get("material_description", ""),
            "material_category": r.get("material_category", ""),
            "specification_grade": r.get("specification_grade", ""),
            "quantity": r.get("quantity", ""),
            "supplier_manufacturer": r.get("supplier_manufacturer", ""),
            "batch_lot_number": r.get("batch_lot_number", ""),
            "delivery_note_ref": r.get("delivery_note_ref", ""),
            "delivery_note_attached": r.get("delivery_note_attached", False),
            "material_technical_approval": r.get("material_technical_approval", False),
            "test_certificate_attached": r.get("test_certificate_attached", False),
            "test_certificate_ref": r.get("test_certificate_ref", ""),
            "test_result_summary": r.get("test_result_summary", ""),
            "status": r.get("status", ""),
            "mir_status": r.get("mir_status", ""),
            "inspection_result": r.get("inspection_result", ""),
            "inspector_name": r.get("inspector_name", ""),
            "consultant_comments": r.get("consultant_comments", ""),
            "material_condition_on_arrival": r.get("material_condition_on_arrival", ""),
            "storage_conditions": r.get("storage_conditions", ""),
            "specification_section": r.get("specification_section", ""),
            "drawing_reference": r.get("drawing_reference", ""),
            "quality_standard": r.get("quality_standard", ""),
            "cost_impact_amount": r.get("cost_impact_amount", 0),
            "priority": r.get("priority", ""),
            "distribution_list": r.get("distribution_list", []),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_material_inspections_list, get_core_material_inspection_detail]
