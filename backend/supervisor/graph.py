"""Supervisor graph builder — StateGraph with full orchestration topology.

Final graph topology:
    [START] -> classify_intent
      |- 'direct'/'clarify' -> direct_response -> [END]
      '- 'delegate' -> plan_queries
           |- single  -> invoke_single -------+
           '- parallel -> fan_out_parallel ----+
                                               '-> collect_responses -> evaluate_completeness
                                                    |- 'followup' (count<2) -> followup_agent -> collect_responses (loop)
                                                    '- 'synthesize' -> synthesize_response -> format_output -> [END]
"""

from __future__ import annotations

import logging

from langgraph.graph import END, StateGraph

from backend.supervisor.state import SupervisorState
from backend.supervisor.nodes.classify_intent import classify_intent_node
from backend.supervisor.nodes.plan_queries import plan_queries_node
from backend.supervisor.nodes.invoke import fan_out_parallel_node, invoke_single_node
from backend.supervisor.nodes.synthesize import (
    collect_responses_node,
    direct_response_node,
    evaluate_completeness_node,
    followup_agent_node,
    format_output_node,
    synthesize_response_node,
)

logger = logging.getLogger(__name__)


def _route_intent(state: SupervisorState) -> str:
    """Route based on classified intent."""
    intent = state.get("intent", "delegate")
    if intent in ("direct", "clarify"):
        return "direct_response"
    return "plan_queries"


def _route_plan(state: SupervisorState) -> str:
    """Route based on number of target agents."""
    targets = state.get("target_agents", [])
    if len(targets) <= 1:
        return "invoke_single"
    return "fan_out_parallel"


def _route_evaluation(state: SupervisorState) -> str:
    """Route based on evaluation: need follow-ups or proceed to synthesis."""
    pending = state.get("pending_followups", [])
    if pending:
        return "followup_agent"
    return "synthesize_response"


def build_supervisor_graph():
    """Build and compile the supervisor orchestration graph."""
    graph = StateGraph(SupervisorState)

    # Add all nodes
    graph.add_node("classify_intent", classify_intent_node)
    graph.add_node("direct_response", direct_response_node)
    graph.add_node("plan_queries", plan_queries_node)
    graph.add_node("invoke_single", invoke_single_node)
    graph.add_node("fan_out_parallel", fan_out_parallel_node)
    graph.add_node("collect_responses", collect_responses_node)
    graph.add_node("evaluate_completeness", evaluate_completeness_node)
    graph.add_node("followup_agent", followup_agent_node)
    graph.add_node("synthesize_response", synthesize_response_node)
    graph.add_node("format_output", format_output_node)

    # Entry point
    graph.set_entry_point("classify_intent")

    # classify_intent -> direct_response | plan_queries
    graph.add_conditional_edges(
        "classify_intent",
        _route_intent,
        {
            "direct_response": "direct_response",
            "plan_queries": "plan_queries",
        },
    )

    # direct_response -> END
    graph.add_edge("direct_response", END)

    # plan_queries -> invoke_single | fan_out_parallel
    graph.add_conditional_edges(
        "plan_queries",
        _route_plan,
        {
            "invoke_single": "invoke_single",
            "fan_out_parallel": "fan_out_parallel",
        },
    )

    # Both invoke paths converge at collect_responses
    graph.add_edge("invoke_single", "collect_responses")
    graph.add_edge("fan_out_parallel", "collect_responses")

    # collect_responses -> evaluate_completeness
    graph.add_edge("collect_responses", "evaluate_completeness")

    # evaluate_completeness -> followup_agent | synthesize_response
    graph.add_conditional_edges(
        "evaluate_completeness",
        _route_evaluation,
        {
            "followup_agent": "followup_agent",
            "synthesize_response": "synthesize_response",
        },
    )

    # followup_agent loops back to collect_responses
    graph.add_edge("followup_agent", "collect_responses")

    # synthesize_response -> format_output -> END
    graph.add_edge("synthesize_response", "format_output")
    graph.add_edge("format_output", END)

    compiled = graph.compile()
    logger.info("Supervisor graph compiled successfully")
    return compiled
