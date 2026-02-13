"""Node functions for the LangGraph QA graph."""

from __future__ import annotations

import logging

from backend.agent.state import AgentState

logger = logging.getLogger(__name__)


def route_to_agent(state: AgentState) -> dict:
    """Validate and default target_agent to 'doc_register'."""
    target = state.get("target_agent")
    if target not in ("doc_register", None):
        logger.warning("Unknown target_agent '%s' – defaulting to doc_register", target)
    return {"target_agent": "doc_register"}


def format_qa_response(state: AgentState) -> dict:
    """Extract the final AI message and tool-call records into QAOutput JSON."""
    messages = state.get("messages", [])
    last_text = ""
    if messages:
        last_text = messages[-1].content if hasattr(messages[-1], "content") else str(messages[-1])

    tool_calls = []
    for msg in messages:
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            for tc in msg.tool_calls:
                tool_calls.append({"tool": tc["name"], "params": tc["args"]})

    return {
        "qa_response": {
            "agent": "doc_register",
            "mode": "qa",
            "project_id": state.get("project_id"),
            "query": state.get("user_query", ""),
            "response": {
                "text": last_text,
                "tool_calls": tool_calls,
            },
        }
    }
