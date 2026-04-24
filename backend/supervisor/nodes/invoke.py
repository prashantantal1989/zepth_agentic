"""Agent invocation nodes — single and parallel agent execution."""

from __future__ import annotations

import asyncio
import logging

from langchain_core.messages import HumanMessage

from backend.agent.registry import build_agent
from backend.supervisor.state import SupervisorState

logger = logging.getLogger(__name__)

AGENT_TIMEOUT_SECONDS = 30
PARALLEL_BATCH_TIMEOUT = 45

_CHART_KEYWORDS = ("chart", "graph", "pie", "donut", "trend", "visualiz", "analytics", "distribution")
_CORE_PREFIXES = ("core_", "edge_", "vec_")


_ANALYSIS_SUFFIX = (
    "\n\nIMPORTANT: Include charts and visual analysis in your response. "
    "Use ```chart blocks for data visualizations (donut for distributions, "
    "column/bar for comparisons, line for trends). Only create charts when "
    "you have real data — never generate empty charts."
)


async def _invoke_agent(
    agent_id: str,
    question: str,
    auth: object,
    base_url: str,
    llm: object,
    projects: list,
    project_id: str,
    qdrant_client: object,
    user_profile: dict | None = None,
    project_context: dict | None = None,
    analysis_mode: str | None = None,
    core_base_url: str = "",
) -> tuple[str, str | None, str | None]:
    """Invoke a single agent and return (agent_id, response, error)."""
    effective_url = core_base_url if (core_base_url and agent_id.startswith(_CORE_PREFIXES)) else base_url
    try:
        agent = build_agent(
            agent_type=agent_id,
            auth=auth,
            base_url=effective_url,
            llm=llm,
            projects=projects,
            project_id=project_id,
            qdrant_client=qdrant_client,
            user_profile=user_profile,
            project_context=project_context,
        )
        effective_question = question
        if analysis_mode:
            effective_question = question + _ANALYSIS_SUFFIX
        result = await asyncio.wait_for(
            agent.ainvoke({"messages": [HumanMessage(content=effective_question)]}),
            timeout=AGENT_TIMEOUT_SECONDS,
        )
        result_messages = result.get("messages", [])
        if result_messages:
            last = result_messages[-1]
            response_text = last.content if hasattr(last, "content") else str(last)
            return (agent_id, response_text, None)
        return (agent_id, "Agent returned no response.", None)
    except asyncio.TimeoutError:
        logger.warning("Agent %s timed out after %ds", agent_id, AGENT_TIMEOUT_SECONDS)
        return (agent_id, None, f"Agent '{agent_id}' timed out after {AGENT_TIMEOUT_SECONDS}s")
    except KeyError as exc:
        logger.error("Unknown agent: %s", agent_id)
        return (agent_id, None, f"Unknown agent: {agent_id} ({exc})")
    except Exception as exc:
        logger.exception("Agent %s invocation failed", agent_id)
        return (agent_id, None, f"Agent '{agent_id}' failed: {exc}")


async def invoke_single_node(state: SupervisorState) -> dict:
    """Invoke a single agent from the query plan."""
    queries = state.get("parallel_queries", [])
    if not queries:
        return {"agent_responses": {}, "agent_errors": {"_plan": "No queries in plan"}}

    q = queries[0]
    agent_id = q["agent"]
    question = q["question"]
    analysis_mode = state.get("analysis_mode")
    if not analysis_mode:
        uq = (state.get("user_query") or "").lower()
        if any(kw in uq for kw in _CHART_KEYWORDS):
            analysis_mode = "auto"

    aid, resp, err = await _invoke_agent(
        agent_id=agent_id,
        question=question,
        auth=state["auth"],
        base_url=state["base_url"],
        llm=state["llm"],
        projects=state["projects"],
        project_id=state.get("project_id", ""),
        qdrant_client=state.get("qdrant_client"),
        user_profile=state.get("user_profile"),
        project_context=state.get("project_context"),
        analysis_mode=analysis_mode,
        core_base_url=state.get("core_base_url", ""),
    )

    responses = {}
    errors = {}
    if resp is not None:
        responses[aid] = resp
    if err is not None:
        errors[aid] = err

    return {"agent_responses": responses, "agent_errors": errors}


async def fan_out_parallel_node(state: SupervisorState) -> dict:
    """Invoke multiple agents concurrently."""
    queries = state.get("parallel_queries", [])
    if not queries:
        return {"agent_responses": {}, "agent_errors": {"_plan": "No queries in plan"}}

    auth = state["auth"]
    base_url = state["base_url"]
    core_base_url = state.get("core_base_url", "")
    llm = state["llm"]
    projects = state["projects"]
    project_id = state.get("project_id", "")
    qdrant_client = state.get("qdrant_client")
    user_profile = state.get("user_profile")
    project_context = state.get("project_context")
    analysis_mode = state.get("analysis_mode")
    if not analysis_mode:
        uq = (state.get("user_query") or "").lower()
        if any(kw in uq for kw in _CHART_KEYWORDS):
            analysis_mode = "auto"

    tasks = [
        _invoke_agent(
            agent_id=q["agent"],
            question=q["question"],
            auth=auth,
            base_url=base_url,
            llm=llm,
            projects=projects,
            project_id=project_id,
            qdrant_client=qdrant_client,
            user_profile=user_profile,
            project_context=project_context,
            analysis_mode=analysis_mode,
            core_base_url=core_base_url,
        )
        for q in queries
    ]

    try:
        results = await asyncio.wait_for(
            asyncio.gather(*tasks, return_exceptions=True),
            timeout=PARALLEL_BATCH_TIMEOUT,
        )
    except asyncio.TimeoutError:
        logger.warning("Parallel batch timed out after %ds", PARALLEL_BATCH_TIMEOUT)
        results = []

    responses = {}
    errors = {}
    for r in results:
        if isinstance(r, Exception):
            errors["_batch"] = str(r)
        elif isinstance(r, tuple):
            aid, resp, err = r
            if resp is not None:
                responses[aid] = resp
            if err is not None:
                errors[aid] = err

    logger.info(
        "Parallel invocation: %d responses, %d errors",
        len(responses),
        len(errors),
    )
    return {"agent_responses": responses, "agent_errors": errors}
