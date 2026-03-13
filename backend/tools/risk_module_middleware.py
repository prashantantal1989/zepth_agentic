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


# ---------------------------------------------------------------------------
# Transform: /risk/getallrisk  →  individual risk records
# ---------------------------------------------------------------------------

def _severity_band(score: int) -> str:
    """Map an overall risk score to a severity band label."""
    if score <= 6:
        return "Low"
    if score <= 12:
        return "Medium"
    if score <= 24:
        return "High"
    return "Critical"


def transform_risk_list_response(raw: dict) -> dict:
    """Extract individual risk records with computed scores."""
    if raw.get("status") != "success" or "data" not in raw:
        raise ValueError(raw.get("message", "Risk list query failed"))

    data = raw["data"]
    if not isinstance(data, list):
        data = [data] if data else []

    risks: list[dict[str, Any]] = []
    for r in data:
        if not isinstance(r, dict):
            continue

        # Consequence values (use 0 for None/missing)
        consequence_fields = [
            "loss_in_cost", "loss_in_time", "loss_in_safety",
            "loss_in_quality", "loss_in_legal", "loss_of_repution",
            "loss_in_project_req",
        ]
        consequence_values = []
        consequence_dict: dict[str, int] = {}
        for f in consequence_fields:
            val = r.get(f)
            val = int(val) if val is not None else 0
            consequence_dict[f] = val
            if val > 0:
                consequence_values.append(val)

        likelihood = int(r.get("likelihood") or 0)
        max_consequence = max(consequence_values) if consequence_values else 0
        overall_risk_score = likelihood * max_consequence

        # Triggers
        all_triggers = r.get("alltriggers") or []
        triggers = [
            {
                "trigger_id": t.get("id"),
                "details": t.get("details", t.get("trigger_details", "")),
            }
            for t in all_triggers
            if isinstance(t, dict)
        ]

        # Mitigations
        all_mitigations = r.get("allmitigation") or []
        mitigations = [
            {
                "mitigation_id": m.get("id"),
                "mitigation_plan": m.get("mitigation_plan", ""),
                "status": m.get("status", ""),
                "target_date": m.get("target_date", ""),
                "action_by": m.get("action_by", ""),
            }
            for m in all_mitigations
            if isinstance(m, dict)
        ]

        risks.append({
            "id": r.get("id"),
            "risk_id": r.get("risk_id"),
            "title": r.get("title", ""),
            "description": r.get("description", ""),
            "category": r.get("category", ""),
            "stage": r.get("stage", ""),
            "risk_level": r.get("risk_level", ""),
            "likelihood": likelihood,
            **consequence_dict,
            "date_of_issue": r.get("date_of_issue", ""),
            "created_by": r.get("created_by", ""),
            "responsible_company": r.get("cmp_name", ""),
            "overdue_mitigation": r.get("overduemitigation", 0),
            "triggers_count": len(triggers),
            "mitigations_count": len(mitigations),
            "triggers": triggers,
            "mitigations": mitigations,
            "overall_risk_score": overall_risk_score,
            "severity_band": _severity_band(overall_risk_score),
        })

    return {"total_risks": len(risks), "risks": risks}
