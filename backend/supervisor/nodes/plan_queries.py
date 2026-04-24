"""Query planning node — decomposes user query into agent-specific sub-questions."""

from __future__ import annotations

import json
import logging

from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI

from backend.agent.registry import get_agent_descriptions
from backend.config import get_settings
from backend.supervisor.state import SupervisorState

logger = logging.getLogger(__name__)

PLAN_PROMPT = """\
You are the query planner for the Zepth AI Agent Network supervisor.
Your job is to decompose the user's question into sub-queries for specialist agents.

## AVAILABLE AGENTS
{agent_catalog}

## INSTRUCTIONS
1. Analyze the user's question
2. Determine which agent(s) are needed
3. For each agent, formulate a precise sub-question
4. Define a synthesis strategy

## OUTPUT FORMAT (strict JSON, no markdown)
{{
  "reasoning": "Brief explanation of your decomposition logic",
  "queries": [
    {{
      "agent": "agent_id",
      "question": "The specific question to ask this agent",
      "purpose": "What this sub-answer contributes to the final response"
    }}
  ],
  "synthesis_strategy": "compare | correlate | summarize | recommend | relay"
}}

## RULES
- Use "relay" strategy when routing to a single agent (pass through its answer)
- Use "compare" when asking similar questions to different agents
- Use "correlate" when combining data from different domains
- Use "summarize" when aggregating information across agents
- Use "recommend" when the user asks for advice requiring multi-domain analysis
- Keep sub-questions focused and specific — don't ask an agent about things outside its domain
- Always include the project_id context if available

## USER IDENTITY
{user_identity}

## USER QUESTION
{user_query}

## CURRENT PROJECT
{project_context_summary}
"""


async def plan_queries_node(state: SupervisorState) -> dict:
    """Plan which agents to query and how to synthesize their answers."""
    settings = get_settings()
    planner_llm = ChatOpenAI(
        model="gpt-4o",
        temperature=0.1,
        api_key=settings.openai_api_key,
    )

    descriptions = get_agent_descriptions()
    agent_filter_prefix = state.get("agent_filter_prefix")
    if agent_filter_prefix:
        descriptions = {k: v for k, v in descriptions.items() if k.startswith(agent_filter_prefix)}
    catalog_lines = []
    for agent_id, info in descriptions.items():
        catalog_lines.append(
            f"- `{agent_id}` ({info['type']}): {info['name']} — {info['description']}"
        )
    agent_catalog = "\n".join(catalog_lines)

    user_query = state["user_query"]
    project_id = state.get("project_id", "not specified")

    # Build project context summary for the planner
    project_context = state.get("project_context")
    if project_context:
        ctx_projects = project_context.get("projects", [])
        current = None
        for p in ctx_projects:
            if str(p.get("project_id")) == str(project_id):
                current = p
                break
        if current:
            ctx_parts = [f"Project ID: {project_id}"]
            if current.get("project_name"):
                ctx_parts.append(f"Name: {current['project_name']}")
            if current.get("project_type"):
                ctx_parts.append(f"Type: {current['project_type']}")
            if current.get("city"):
                ctx_parts.append(f"City: {current['city']}")
            if current.get("status"):
                ctx_parts.append(f"Status: {current['status']}")
            project_context_summary = "\n".join(ctx_parts)
        else:
            project_context_summary = f"Project ID: {project_id}"
    else:
        project_context_summary = f"Project ID: {project_id}"

    # Build user identity context for the planner
    user_profile = state.get("user_profile")
    if user_profile:
        first = user_profile.get("first_name", "")
        last = user_profile.get("last_name", "")
        full_name = f"{first} {last}".strip() or "Unknown"
        email = user_profile.get("email", "Unknown")
        uid = user_profile.get("user_id", "Unknown")
        user_identity = (
            f"Name: {full_name}, Email: {email}, User ID: {uid}\n"
            "When the user says \"me\", \"my\", or \"I\", rewrite sub-questions to use "
            f"this user's name ({full_name}) or user_id ({uid}) explicitly."
        )
    else:
        user_identity = "Not available"

    prompt = PLAN_PROMPT.format(
        agent_catalog=agent_catalog,
        user_query=user_query,
        project_context_summary=project_context_summary,
        user_identity=user_identity,
    )

    response = await planner_llm.ainvoke([HumanMessage(content=prompt)])
    raw = response.content.strip()

    # Strip markdown code fences if present
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1] if "\n" in raw else raw[3:]
    if raw.endswith("```"):
        raw = raw[:-3]
    raw = raw.strip()

    try:
        plan = json.loads(raw)
    except json.JSONDecodeError:
        logger.error("Failed to parse query plan JSON: %.200s", raw)
        # Fallback: single-agent delegation
        agent_filter_prefix = state.get("agent_filter_prefix")
        fallback_agent = "core_document_register" if agent_filter_prefix == "core_" else "doc_register"
        plan = {
            "reasoning": f"Failed to parse plan, defaulting to {fallback_agent}",
            "queries": [{"agent": fallback_agent, "question": user_query, "purpose": "fallback"}],
            "synthesis_strategy": "relay",
        }

    queries = plan.get("queries", [])
    target_agents = list({q["agent"] for q in queries})

    logger.info(
        "Query plan: %d agent(s) [%s], strategy=%s",
        len(target_agents),
        ", ".join(target_agents),
        plan.get("synthesis_strategy", "unknown"),
    )

    return {
        "query_plan": plan,
        "target_agents": target_agents,
        "parallel_queries": queries,
    }
