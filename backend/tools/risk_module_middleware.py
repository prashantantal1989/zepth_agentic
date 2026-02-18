"""Response transforms for Zepth Risk Module APIs."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Transform: /risk/dashboard  →  clean risk summary
# ---------------------------------------------------------------------------

def transform_risk_dashboard_response(raw: dict) -> dict:
    """Extract risk register summary statistics and filter vocabularies."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Risk dashboard query failed"))

    data = raw["data"]

    risk_count = data.get("risk_count", 0)
    assessment_count = data.get("assessment_count", 0)
    overdue_count = data.get("overdue_count", 0)
    unassessed_count = risk_count - assessment_count

    # Extract companies (flatten to id, name, role)
    companies: list[dict[str, Any]] = []
    for c in data.get("responsible_company", []):
        if not isinstance(c, dict):
            continue
        cid = c.get("id")
        if cid is None:
            continue
        companies.append({
            "id": cid,
            "name": c.get("name", c.get("company_name", "")),
            "role": c.get("role", c.get("category", "")),
        })

    # Extract stages (flatten to name list)
    stages: list[str] = []
    for s in data.get("stage", []):
        if isinstance(s, dict):
            name = s.get("name", s.get("stage_name", ""))
            if name:
                stages.append(name)
        elif isinstance(s, str) and s:
            stages.append(s)

    # Extract categories (flatten to name list)
    categories: list[str] = []
    for cat in data.get("all_category", []):
        if isinstance(cat, dict):
            name = cat.get("name", cat.get("category_name", ""))
            if name:
                categories.append(name)
        elif isinstance(cat, str) and cat:
            categories.append(cat)

    # Risk type flags
    risk_types: dict[str, Any] = {}
    risk_type_arr = data.get("risk_type_arra", data.get("risk_type_array", {}))
    if isinstance(risk_type_arr, dict):
        for key in ["safety", "quality", "legal", "reputation", "project_requirements"]:
            risk_types[key] = risk_type_arr.get(key)

    return {
        "project_name": data.get("project_name", ""),
        "project_code": data.get("project_code", ""),
        "risk_count": risk_count,
        "assessment_count": assessment_count,
        "overdue_count": overdue_count,
        "unassessed_count": unassessed_count,
        "risk_ai_enabled": bool(data.get("is_risk_ai_enabled", 0)),
        "companies": companies,
        "stages": stages,
        "categories": categories,
        "risk_types": risk_types,
    }


# ---------------------------------------------------------------------------
# Transform: /risk/index  →  scoring definitions
# ---------------------------------------------------------------------------

def transform_risk_index_response(raw: dict) -> dict:
    """Extract risk scoring definitions (likelihood + 7 consequence scales)."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Risk index query failed"))

    data = raw["data"]

    # Build scoring scales from risk definition data
    scoring_scales: dict[str, dict[str, str]] = {
        "likelihood": {
            "1": "Very Low (2-5%)",
            "2": "Low (6-10%)",
            "3": "Medium (11-20%)",
            "4": "High (21-40%)",
            "5": "Very High (41-80%)",
            "6": "Almost Certain (>80%)",
        },
        "cost": {
            "1": "<1K",
            "2": "1K-10K",
            "3": "10K-100K",
            "4": "100K-1M",
            "5": "1M-10M",
            "6": ">10M",
        },
        "time": {
            "1": "≤7d",
            "2": "8-14d",
            "3": "15-30d",
            "4": "31-59d",
            "5": "60-89d",
            "6": "≥90d",
        },
        "safety": {
            "1": "Very minor",
            "2": "Minor/first aid",
            "3": "Severe/hospitalized",
            "4": "Temporary impairment",
            "5": "Permanent impairment",
            "6": "Death",
        },
        "quality": {
            "1": "No change",
            "2": "Minor change",
            "3": "Major change",
            "4": "Functional change",
            "5": "Unacceptable",
            "6": "Defective",
        },
        "legal": {
            "1": "Easy dispute",
            "2": "Compromise",
            "3": "Legal interference",
            "4": "Arbitration (win)",
            "5": "Arbitration (loss)",
            "6": "Criminal",
        },
        "reputation": {
            "1": "Insignificant",
            "2": "Minor",
            "3": "Moderate",
            "4": "Severe",
            "5": "Significant",
            "6": "Critical",
        },
        "project_requirements": {
            "1": "No effect",
            "2": "Negligible",
            "3": "Tolerable",
            "4": "Minor changes",
            "5": "Major changes",
            "6": "Unacceptable deviation",
        },
    }

    # Try to extract scoring from the actual API response if available
    risk_def = data.get("risk_definition", data.get("risk_definitions", {}))
    if isinstance(risk_def, dict):
        # Override defaults with project-specific scales if present
        for scale_key in scoring_scales:
            api_scale = risk_def.get(scale_key)
            if isinstance(api_scale, dict) and api_scale:
                scoring_scales[scale_key] = {
                    str(k): str(v) for k, v in api_scale.items()
                }

    # Extract filter vocabularies (same as dashboard)
    companies: list[dict[str, Any]] = []
    for c in data.get("responsible_company", []):
        if isinstance(c, dict) and c.get("id") is not None:
            companies.append({
                "id": c["id"],
                "name": c.get("name", c.get("company_name", "")),
                "role": c.get("role", c.get("category", "")),
            })

    stages: list[str] = []
    for s in data.get("stage", []):
        name = s.get("name", "") if isinstance(s, dict) else str(s)
        if name:
            stages.append(name)

    categories: list[str] = []
    for cat in data.get("all_category", []):
        name = cat.get("name", "") if isinstance(cat, dict) else str(cat)
        if name:
            categories.append(name)

    return {
        "scoring_scales": scoring_scales,
        "companies": companies,
        "stages": stages,
        "categories": categories,
    }
