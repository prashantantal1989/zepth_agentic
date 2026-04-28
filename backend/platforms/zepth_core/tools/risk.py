"""Zepth Core Risk Management tools — call Express API at :4000."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def create_core_risk_tools(auth, base_url: str, **kwargs):
    """Return LangChain tools for the core_risk agent."""

    _base = base_url.rstrip("/")

    def _auth_body() -> dict:
        return {"token": auth.get_valid_token(), "user_id": str(auth.user_id)}

    def _is_error(raw) -> bool:
        if not isinstance(raw, dict):
            return False
        return "error" in raw or raw.get("status") == "error" or raw.get("status") is False

    @tool
    def get_core_risk_list(
        project_id: str,
        status: Optional[str] = None,
        category: Optional[str] = None,
        min_score: Optional[int] = None,
        max_score: Optional[int] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> dict:
        """List risks for a project with optional filters.

        Returns risks with id, reference_number, title, category, probability,
        impact, risk_score, residual_score, status, owner, due_date, cost_exposure,
        and schedule_impact_days.

        Args:
            project_id: The project ID
            status: Filter by status — 'identified' / 'mitigating' / 'closed' / 'accepted'
            category: Filter by category e.g. 'Safety', 'Financial', 'Schedule'
            min_score: Minimum risk score (1-25)
            max_score: Maximum risk score (1-25)
            search: Keyword search across title/description
            page: Page number (1-based). Default: 1
            page_size: Items per page. Default: 50. Use 100 for analytics.
        """
        pid = int(project_id)
        body: dict = {**_auth_body(), "project_id": pid, "page": page, "page_size": page_size}
        if status:
            body["status"] = status
        if category:
            body["category"] = category
        if min_score is not None:
            body["min_score"] = min_score
        if max_score is not None:
            body["max_score"] = max_score
        if search:
            body["search"] = search

        raw = safe_request(
            "POST", f"{_base}/risk/list",
            headers=auth.get_auth_headers(),
            json=body,
            context="listing core risks",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to list risks"}

        items = raw.get("data", []) if isinstance(raw, dict) else []
        total = raw.get("total", 0) if isinstance(raw, dict) else 0

        records = []
        for r in (items if isinstance(items, list) else []):
            owner = r.get("owner") or {}
            owner_name = ""
            if isinstance(owner, dict):
                owner_name = f"{owner.get('first_name', '')} {owner.get('last_name', '')}".strip()
            records.append({
                "id": r.get("id"),
                "reference_number": r.get("reference_number", ""),
                "title": r.get("title", ""),
                "category": r.get("category", ""),
                "status": r.get("status", ""),
                "probability": r.get("probability"),
                "impact": r.get("impact"),
                "risk_score": r.get("risk_score"),
                "residual_score": r.get("residual_score"),
                "owner": owner_name,
                "due_date": r.get("due_date", ""),
                "cost_exposure": r.get("cost_exposure"),
                "schedule_impact_days": r.get("schedule_impact_days"),
            })

        # Compute summary stats
        scores = [r["risk_score"] for r in records if r["risk_score"] is not None]
        statuses: dict = {}
        categories: dict = {}
        for r in records:
            s = r["status"] or "unknown"
            statuses[s] = statuses.get(s, 0) + 1
            c = r["category"] or "uncategorized"
            categories[c] = categories.get(c, 0) + 1

        critical = sum(1 for s in scores if s >= 20)
        high = sum(1 for s in scores if 13 <= s < 20)
        medium = sum(1 for s in scores if 7 <= s < 13)
        low = sum(1 for s in scores if s < 7)

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "summary": {
                "by_status": statuses,
                "by_category": categories,
                "by_severity": {"critical": critical, "high": high, "medium": medium, "low": low},
            },
            "risks": records,
        }

    @tool
    def get_core_risk_detail(risk_id: str) -> dict:
        """Get full details for a single risk including mitigations.

        Returns complete risk data: description, scoring, owner, dates,
        cost_exposure, schedule_impact, and all mitigation actions.

        Args:
            risk_id: Numeric risk ID
        """
        rid = int(risk_id)
        raw = safe_request(
            "POST", f"{_base}/risk/details",
            headers=auth.get_auth_headers(),
            json={**_auth_body(), "id": rid},
            context="fetching core risk details",
        )
        if _is_error(raw):
            return raw if isinstance(raw, dict) else {"error": "Failed to fetch risk"}

        data = raw.get("data", raw) if isinstance(raw, dict) else raw
        r = data[0] if isinstance(data, list) and data else (data if isinstance(data, dict) else {})

        owner = r.get("owner") or {}
        owner_name = ""
        if isinstance(owner, dict):
            owner_name = f"{owner.get('first_name', '')} {owner.get('last_name', '')}".strip()

        mitigations = []
        for m in (r.get("risk_mitigations") or []):
            mitigations.append({
                "id": m.get("id"),
                "title": m.get("title", ""),
                "description": m.get("description", ""),
                "status": m.get("status", ""),
                "due_date": m.get("due_date", ""),
                "cost": m.get("cost"),
                "effectiveness": m.get("effectiveness", ""),
                "completed_date": m.get("completed_date"),
            })

        return {
            "id": r.get("id"),
            "reference_number": r.get("reference_number", ""),
            "title": r.get("title", ""),
            "description": r.get("description", ""),
            "category": r.get("category", ""),
            "status": r.get("status", ""),
            "probability": r.get("probability"),
            "impact": r.get("impact"),
            "risk_score": r.get("risk_score"),
            "residual_probability": r.get("residual_probability"),
            "residual_impact": r.get("residual_impact"),
            "residual_score": r.get("residual_score"),
            "owner": owner_name,
            "due_date": r.get("due_date"),
            "closed_date": r.get("closed_date"),
            "cost_exposure": r.get("cost_exposure"),
            "schedule_impact_days": r.get("schedule_impact_days"),
            "insurance_required": r.get("insurance_required"),
            "contract_clause": r.get("contract_clause", ""),
            "related_activity": r.get("related_activity", ""),
            "remarks": r.get("remarks", ""),
            "mitigations": mitigations,
            "created_at": r.get("created_at", ""),
            "updated_at": r.get("updated_at", ""),
        }

    return [get_core_risk_list, get_core_risk_detail]
