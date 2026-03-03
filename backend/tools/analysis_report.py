"""Shared analysis report tool — callable by any API-based agent.

Provides ``generate_analysis_report`` as a LangChain @tool that invokes the
analysis sub-graph and returns an inline report payload.

The report payload is stored in an in-memory cache keyed by ``report_id``.
``routes.py`` retrieves it after the agent run and embeds it in the API response.
"""

from __future__ import annotations

import logging
from typing import Any, Optional
from uuid import uuid4

from langchain_core.tools import tool

from backend.analysis.graph import build_analysis_graph

logger = logging.getLogger(__name__)

# In-memory report cache: {report_id: report_payload}
# Entries are popped after retrieval (single-use).
_report_cache: dict[str, dict] = {}


def get_cached_report(report_id: str) -> dict | None:
    """Retrieve and remove a cached report payload."""
    return _report_cache.pop(report_id, None)


def create_analysis_tools(llm: Any) -> list:
    """Create and return the analysis tool list, bound to the given LLM.

    The analysis sub-graph is compiled once and reused across invocations.
    """
    analysis_graph = build_analysis_graph(llm)

    @tool
    async def generate_analysis_report(
        user_query: str,
        agent_id: str,
        raw_data: dict,
        project_id: Optional[str] = None,
        analysis_mode: str = "agent_initiated",
    ) -> dict:
        """Generate a rich analysis report with charts, tables, KPI cards, and narrative insights.

        Use this tool when the user asks for detailed analytics, trend analysis,
        multi-dimensional breakdowns, or when you have collected enough raw data
        to produce a comprehensive visual report.

        IMPORTANT:
        - First fetch ALL relevant data using your domain tools.
        - Pass the COMPLETE raw data as a dict with descriptive keys.
        - The tool will plan the analysis, transform data, and build the report.

        Args:
            user_query: The user's original question or analysis request.
            agent_id: Your agent identifier (e.g., "submittal", "rfi").
            raw_data: Dict of all fetched data. Keys should be descriptive
                      (e.g., "submittals", "dashboard_kpis", "packages").
                      Values should be lists of dicts or nested dicts.
            project_id: The current project ID (optional).
            analysis_mode: "agent_initiated" or "user_initiated".

        Returns:
            Dict with type="analysis_report", report_id, summary, and title.
        """
        report_id = str(uuid4())

        try:
            initial_state = {
                "user_query": user_query,
                "agent_id": agent_id,
                "raw_data": raw_data,
                "project_id": project_id,
                "analysis_mode": analysis_mode,
                "analysis_plan": None,
                "chart_specs": [],
                "table_specs": [],
                "insight_prompts": [],
                "processed_datasets": {},
                "report_sections": [],
                "report_metadata": {},
                "report_payload": None,
                "validation_errors": [],
                "retry_count": 0,
            }

            result = await analysis_graph.ainvoke(initial_state)

            report_payload = result.get("report_payload")
            if not report_payload:
                return {
                    "type": "analysis_report",
                    "error": "Report generation failed — no payload produced.",
                    "validation_errors": result.get("validation_errors", []),
                }

            # Cache for retrieval by routes.py
            _report_cache[report_id] = report_payload

            return {
                "type": "analysis_report",
                "report_id": report_id,
                "summary": report_payload.get("summary", ""),
                "title": report_payload.get("metadata", {}).get("title", "Analysis Report"),
            }

        except Exception as exc:
            logger.exception("Analysis report generation failed")
            return {
                "type": "analysis_report",
                "error": f"Report generation failed: {exc}",
            }

    return [generate_analysis_report]
