"""AnalysisState — TypedDict for the analysis sub-graph."""

from __future__ import annotations

from typing import Optional, TypedDict


class AnalysisState(TypedDict):
    user_query: str
    agent_id: str
    raw_data: dict
    project_id: Optional[str]
    analysis_mode: str  # "agent_initiated" | "user_initiated"
    analysis_plan: Optional[dict]
    chart_specs: list[dict]
    table_specs: list[dict]
    insight_prompts: list[str]
    processed_datasets: dict
    report_sections: list[dict]
    report_metadata: dict
    report_payload: Optional[dict]
    validation_errors: list[str]
    retry_count: int
