"""plan_analysis node — LLM generates the analysis blueprint."""

from __future__ import annotations

import json
import logging
from typing import Any

from backend.analysis.state import AnalysisState

logger = logging.getLogger(__name__)

PLAN_SYSTEM_PROMPT = """\
You are an expert data analyst for construction project management.

Given a user query and raw data, produce an analysis blueprint as JSON.

The blueprint describes WHAT to analyze and HOW to present it.

Reply ONLY with valid JSON in this exact schema:
{
  "title": "Report title",
  "subtitle": "One-line description",
  "sections": [
    {
      "type": "kpi_card",
      "title": "Section title",
      "data_source": "key into processed datasets",
      "cards": [
        {"label": "Metric Name", "value_field": "field_name", "format": "number|percentage"}
      ]
    },
    {
      "type": "chart",
      "title": "Chart title",
      "chart_type": "column|bar|line|stacked_column|pie|doughnut",
      "data_source": "key into processed datasets",
      "x_field": "x",
      "y_field": "y"
    },
    {
      "type": "table",
      "title": "Table title",
      "data_source": "key into processed datasets",
      "columns": [{"field": "col_name", "headerText": "Display Name"}],
      "sort_field": "optional_field",
      "max_rows": 20
    },
    {
      "type": "insight",
      "title": "Insight prompt / question to analyze"
    }
  ],
  "data_transforms": [
    {
      "output_key": "dataset_name",
      "source_path": "path.in.raw_data",
      "operation": "summary|count_by|group_by|trend_by_month|top_n|percentage_breakdown|passthrough",
      "params": {"key": "field_name"}
    }
  ]
}

AVAILABLE OPERATIONS AND THEIR RETURN SHAPES:
- "summary": returns {"total": N, "<category>": count, "unique_<key>": M, ...}
  → USE THIS for KPI card data sources. value_field can be "total" or any category name.
- "count_by": returns {"<category>": count, ...}
  → Use for charts (pie, doughnut, column, bar). NOT for KPI cards.
- "percentage_breakdown": returns [{"label", "count", "percentage"}, ...]
  → Use for charts or tables.
- "trend_by_month": returns [{"month": "YYYY-MM", "value": N}, ...]
  → Use for line/column time-series charts.
- "top_n": returns [record1, record2, ...] sorted
  → Use for tables.
- "group_by": returns {"<value>": [records], ...}
  → Use for multi-series charts.
- "passthrough": returns raw data unchanged.

CRITICAL: For KPI sections, ALWAYS use "summary" as the transform operation.
Do NOT use "count_by" as a KPI data source — it lacks aggregate fields.

Example: To show KPI cards AND a pie chart for transmittal statuses:
  data_transforms:
    - output_key: "status_summary", source_path: "transmittals", operation: "summary", params: {"key": "status"}
    - output_key: "status_chart", source_path: "transmittals", operation: "count_by", params: {"key": "status"}
  sections:
    - type: "kpi_card", data_source: "status_summary", cards: [{"label": "Total", "value_field": "total"}, {"label": "Issued for Construction", "value_field": "Issued for Construction"}]
    - type: "chart", chart_type: "pie", data_source: "status_chart", x_field: "x", y_field: "y"

Rules:
- Order sections logically: KPI cards first, then charts, then tables, then insights.
- Use 2-4 KPI cards maximum per kpi_card section.
- Use 1-3 charts.
- Use 0-2 tables.
- Use 1-2 insight sections.
- data_source keys must match output_key values in data_transforms.
- Use descriptive, human-readable titles.
- Choose chart types that best represent the data relationships.
"""


def make_plan_analysis_node(llm: Any):
    """Return a plan_analysis node function bound to the given LLM."""

    async def plan_analysis(state: AnalysisState) -> dict:
        user_query = state["user_query"]
        raw_data = state["raw_data"]
        agent_id = state.get("agent_id", "unknown")

        # Build a compact preview of the raw data for the LLM
        data_preview = _build_data_preview(raw_data)

        user_msg = (
            f"User query: {user_query}\n"
            f"Agent: {agent_id}\n\n"
            f"Available raw data:\n{data_preview}\n\n"
            "Generate the analysis blueprint JSON."
        )

        try:
            response = await llm.ainvoke([
                {"role": "system", "content": PLAN_SYSTEM_PROMPT},
                {"role": "user", "content": user_msg},
            ])
            content = response.content.strip()

            # Extract JSON from possible markdown fences
            if "```" in content:
                start = content.index("{")
                end = content.rindex("}") + 1
                content = content[start:end]

            plan = json.loads(content)

            # Extract specs by type for downstream nodes
            chart_specs = [s for s in plan.get("sections", []) if s.get("type") == "chart"]
            table_specs = [s for s in plan.get("sections", []) if s.get("type") == "table"]
            insight_prompts = [
                s.get("title", "") for s in plan.get("sections", []) if s.get("type") == "insight"
            ]

            return {
                "analysis_plan": plan,
                "chart_specs": chart_specs,
                "table_specs": table_specs,
                "insight_prompts": insight_prompts,
                "report_metadata": {
                    "title": plan.get("title", "Analysis Report"),
                    "subtitle": plan.get("subtitle", ""),
                    "agent_id": agent_id,
                },
            }
        except Exception as exc:
            logger.exception("plan_analysis failed")
            return {
                "analysis_plan": None,
                "validation_errors": [f"Plan generation failed: {exc}"],
            }

    return plan_analysis


def _build_data_preview(raw_data: dict, max_items: int = 5) -> str:
    """Build a compact preview of raw_data for the LLM."""
    parts = []
    for key, value in raw_data.items():
        if isinstance(value, list):
            count = len(value)
            sample = value[:max_items]
            # Show field names from first record
            fields = list(sample[0].keys()) if sample and isinstance(sample[0], dict) else []
            parts.append(
                f"  {key}: list[{count} records], fields={fields}\n"
                f"    sample: {json.dumps(sample, default=str)[:500]}"
            )
        elif isinstance(value, dict):
            keys = list(value.keys())[:20]
            parts.append(f"  {key}: dict, keys={keys}")
        else:
            parts.append(f"  {key}: {type(value).__name__} = {str(value)[:200]}")
    return "\n".join(parts)
