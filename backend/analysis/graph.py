"""Analysis sub-graph — linear pipeline for generating analysis reports.

Pipeline: plan_analysis → gather_data → build_report → validate_report
Conditional: if validation fails and retry_count < 1, loop back to build_report.
"""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, StateGraph

from backend.analysis.nodes.build_report import make_build_report_node
from backend.analysis.nodes.gather_data import gather_data
from backend.analysis.nodes.plan_analysis import make_plan_analysis_node
from backend.analysis.nodes.validate_report import validate_report
from backend.analysis.state import AnalysisState


def build_analysis_graph(llm: Any):
    """Compile and return the analysis StateGraph.

    The LLM is captured via closure so each node that needs it can use it.
    """
    plan_analysis = make_plan_analysis_node(llm)
    build_report = make_build_report_node(llm)

    graph = StateGraph(AnalysisState)

    # Add nodes
    graph.add_node("plan_analysis", plan_analysis)
    graph.add_node("gather_data", gather_data)
    graph.add_node("build_report", build_report)
    graph.add_node("validate_report", validate_report)

    # Linear edges
    graph.set_entry_point("plan_analysis")
    graph.add_edge("plan_analysis", "gather_data")
    graph.add_edge("gather_data", "build_report")
    graph.add_edge("build_report", "validate_report")

    # Conditional edge: retry once on validation failure
    graph.add_conditional_edges(
        "validate_report",
        _should_retry,
        {
            "retry": "build_report",
            "done": END,
        },
    )

    return graph.compile()


def _should_retry(state: AnalysisState) -> str:
    """Decide whether to retry build_report or finish."""
    errors = state.get("validation_errors", [])
    retry_count = state.get("retry_count", 0)

    if errors and retry_count < 2:
        return "retry"
    return "done"
