"""build_report node — assembles final report_payload from plan + processed data."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from backend.analysis.builders.chart_builder import build_chart_section
from backend.analysis.builders.insight_builder import generate_insight
from backend.analysis.builders.kpi_builder import build_kpi_section
from backend.analysis.builders.table_builder import build_table_section
from backend.analysis.state import AnalysisState
from backend.analysis.transforms.formatters import to_syncfusion_series

logger = logging.getLogger(__name__)


def make_build_report_node(llm: Any):
    """Return a build_report node function bound to the given LLM."""

    async def build_report(state: AnalysisState) -> dict:
        plan = state.get("analysis_plan")
        datasets = state.get("processed_datasets", {})
        metadata = state.get("report_metadata", {})
        user_query = state.get("user_query", "")

        if not plan:
            return {
                "validation_errors": ["Cannot build report without analysis plan"],
            }

        sections_spec = plan.get("sections", [])
        built_sections: list[dict] = []

        for spec in sections_spec:
            section_type = spec.get("type", "")
            try:
                if section_type == "chart":
                    # Convert count_by/percentage dicts to Syncfusion arrays
                    _ensure_chart_data(spec, datasets)
                    section = build_chart_section(spec, datasets)
                elif section_type == "table":
                    section = build_table_section(spec, datasets)
                elif section_type == "kpi_card":
                    _ensure_kpi_data(spec, datasets)
                    section = build_kpi_section(spec, datasets)
                elif section_type == "insight":
                    section = await generate_insight(
                        prompt=spec.get("title", ""),
                        datasets=datasets,
                        query=user_query,
                        llm=llm,
                    )
                else:
                    logger.warning("Unknown section type: %s", section_type)
                    continue

                built_sections.append(section)

            except Exception as exc:
                logger.warning("Failed to build section %r: %s", spec.get("title"), exc)
                built_sections.append({
                    "type": section_type,
                    "title": spec.get("title", "Error"),
                    "error": str(exc),
                })

        # Build summary text
        summary = _generate_summary(metadata, built_sections)

        report_payload = {
            "metadata": {
                "title": metadata.get("title", "Analysis Report"),
                "subtitle": metadata.get("subtitle", ""),
                "agent_id": metadata.get("agent_id", ""),
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "query": user_query,
            },
            "sections": built_sections,
            "summary": summary,
        }

        return {"report_payload": report_payload, "report_sections": built_sections}

    return build_report


def _ensure_chart_data(spec: dict, datasets: dict) -> None:
    """Pre-process chart datasets: convert count_by dicts to Syncfusion arrays."""
    data_key = spec.get("data_source", "")
    raw = datasets.get(data_key)

    if isinstance(raw, dict) and not spec.get("series_field"):
        # count_by or group_by result — convert to [{x, y, color}, ...]
        x_field = spec.get("x_field", "x")
        y_field = spec.get("y_field", "y")
        arr = to_syncfusion_series(raw, x_field, y_field)
        datasets[data_key] = arr


def _ensure_kpi_data(spec: dict, datasets: dict) -> None:
    """Inject 'total' key into count_by dicts for KPI resolution."""
    data_key = spec.get("data_source", "")
    raw = datasets.get(data_key)
    if isinstance(raw, dict) and "total" not in raw:
        nums = [v for v in raw.values() if isinstance(v, (int, float))]
        if nums:
            raw["total"] = sum(nums)


def _generate_summary(metadata: dict, sections: list[dict]) -> str:
    """Generate a short summary string from the report structure."""
    title = metadata.get("title", "Analysis Report")
    n_charts = sum(1 for s in sections if s.get("type") == "chart")
    n_tables = sum(1 for s in sections if s.get("type") == "table")
    n_kpis = sum(1 for s in sections if s.get("type") == "kpi_card")
    n_insights = sum(1 for s in sections if s.get("type") == "insight")

    parts = []
    if n_kpis:
        parts.append(f"{n_kpis} KPI card(s)")
    if n_charts:
        parts.append(f"{n_charts} chart(s)")
    if n_tables:
        parts.append(f"{n_tables} table(s)")
    if n_insights:
        parts.append(f"{n_insights} insight(s)")

    content_desc = ", ".join(parts) if parts else "no visual sections"
    return f"{title} — includes {content_desc}."
