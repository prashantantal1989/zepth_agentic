"""Dynamic tool factory — creates one tool per registered agent for the supervisor."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from langchain_core.tools import tool

from backend.agent.registry import AGENT_REGISTRY, build_agent

logger = logging.getLogger(__name__)

AGENT_TIMEOUT_SECONDS = 30


def create_supervisor_tools(
    auth: Any,
    base_url: str,
    llm: Any,
    projects: list[dict[str, Any]],
    project_id: str,
    qdrant_client: Any = None,
    project_context: dict[str, Any] | None = None,
) -> list:
    """Create one LangChain tool per registered agent (excluding 'supervisor').

    Each tool wraps ``build_agent()`` + ``ainvoke()`` so the supervisor can
    call any agent by invoking its tool with a question string.
    """
    tools = []

    for agent_id, config in AGENT_REGISTRY.items():
        if agent_id == "supervisor":
            continue

        # Capture loop vars for closure
        _agent_id = agent_id
        _name = config["name"]
        _desc = config["description"]

        @tool(name=f"query_{_agent_id}", description=f"Query the {_name} agent: {_desc}")
        async def _query_agent(
            question: str,
            _aid: str = _agent_id,
        ) -> str:
            """Send a question to a specialist agent and return its response."""
            try:
                agent = build_agent(
                    agent_type=_aid,
                    auth=auth,
                    base_url=base_url,
                    llm=llm,
                    projects=projects,
                    project_id=project_id,
                    qdrant_client=qdrant_client,
                    project_context=project_context,
                )
                from langchain_core.messages import HumanMessage

                result = await asyncio.wait_for(
                    agent.ainvoke({"messages": [HumanMessage(content=question)]}),
                    timeout=AGENT_TIMEOUT_SECONDS,
                )
                # Extract final AI response text
                result_messages = result.get("messages", [])
                if result_messages:
                    last = result_messages[-1]
                    return last.content if hasattr(last, "content") else str(last)
                return "Agent returned no response."
            except asyncio.TimeoutError:
                logger.warning("Agent %s timed out after %ds", _aid, AGENT_TIMEOUT_SECONDS)
                return f"[ERROR] Agent '{_aid}' timed out after {AGENT_TIMEOUT_SECONDS}s."
            except Exception as exc:
                logger.exception("Agent %s invocation failed", _aid)
                return f"[ERROR] Agent '{_aid}' failed: {exc}"

        tools.append(_query_agent)

    return tools
