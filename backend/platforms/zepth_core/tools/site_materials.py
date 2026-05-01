"""Zepth Core Site Materials tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_site_materials_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_site_materials agent."""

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
    def get_core_site_materials_list(
        project_id: str,
        status: Optional[str] = None,
        category_id: Optional[int] = None,
        page: int = 0,
        page_size: int = 20,
    ) -> dict:
        """List site materials for a project with optional filters.

        Args:
            project_id: The project ID
            status: Filter by status — 'available' / 'depleted' / 'ordered'
            category_id: Filter by material category ID
            page: Page number (1-based). Default: 1
            page_size: Items per page. Default: 20.
        """
        pid = int(project_id)
        body: dict = {**_auth_body(), "project_id": pid, "page": page, "page_size": page_size}
        if status:
            body["status"] = status
        if category_id is not None:
            body["category_id"] = category_id

        raw = safe_request(
            "POST", f"{_base}/material/listMaterialByProject",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core site materials",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list site materials"}

        # API returns: { "data": { "list": [...], "total_item": N, "total_value": N, ... } }
        data_obj = raw.get("data", {}) if isinstance(raw, dict) else {}
        if isinstance(data_obj, dict):
            items = data_obj.get("list", [])
            total = data_obj.get("total_item", len(items))
            total_value = data_obj.get("total_value", 0)
            total_low_stock = data_obj.get("total_low_stock", 0)
            project_currency = data_obj.get("project_currency", "")
        else:
            items, total, total_value, total_low_stock, project_currency = [], 0, 0, 0, ""

        records = []
        for r in (items if isinstance(items, list) else []):
            records.append({
                "id": r.get("id"),
                "ref": r.get("ref", ""),
                "name": r.get("name", ""),
                "unit": r.get("unit", ""),
                "quantity": r.get("quantity"),
                "price_per_unit": r.get("price_per_unit"),
                "total_quantity_price": r.get("total_quantity_price"),
                "specification": r.get("specification", ""),
                "material_grade": r.get("material_grade", ""),
                "is_low_quantity": r.get("is_low_quantity", False),
                "enable_low_stock_alert": r.get("enable_low_stock_alert", False),
                "minimum_quantity": r.get("minimum_quantity", 0),
                "expiry_date": r.get("expiry_date"),
                "sds_attached": r.get("sds_attached", False),
                "created_at": r.get("created_at", ""),
            })

        return {
            "total": total,
            "total_value": total_value,
            "total_low_stock": total_low_stock,
            "project_currency": project_currency,
            "site_materials": records,
        }

    @tool
    def get_core_site_material_detail(material_id: str) -> dict:
        """Get full details for a single site material record.

        Args:
            material_id: Numeric material record ID
        """
        rid = int(material_id)
        raw = safe_request(
            "GET", f"{_base}/material/{rid}",
            headers=auth.get_auth_headers(),
            context="fetching core site material details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch site material"}

        r = _data(raw, raw)
        if isinstance(r, list) and r:
            r = r[0]
        r = r if isinstance(r, dict) else {}

        return {
            "id": r.get("id"),
            "ref": r.get("ref", ""),
            "name": r.get("name", ""),
            "unit": r.get("unit", ""),
            "quantity": r.get("quantity"),
            "price_per_unit": r.get("price_per_unit"),
            "total_quantity_price": r.get("total_quantity_price"),
            "specification": r.get("specification", ""),
            "material_grade": r.get("material_grade", ""),
            "is_low_quantity": r.get("is_low_quantity", False),
            "enable_low_stock_alert": r.get("enable_low_stock_alert", False),
            "minimum_quantity": r.get("minimum_quantity", 0),
            "expiry_date": r.get("expiry_date"),
            "sds_attached": r.get("sds_attached", False),
            "lead_time_days": r.get("lead_time_days", 0),
            "created_at": r.get("created_at", ""),
        }

    return [get_core_site_materials_list, get_core_site_material_detail]
