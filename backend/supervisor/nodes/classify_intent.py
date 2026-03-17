"""Intent classification node — decides whether to delegate, respond directly, or clarify."""

from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI

from backend.config import get_settings
from backend.supervisor.state import SupervisorState

logger = logging.getLogger(__name__)

CLASSIFY_PROMPT = """\
You are an intent classifier for the Zepth AI Agent Network supervisor.

Given the user's message and recent conversation context, classify the intent
into exactly one of these categories:

- **delegate**: The user is asking a question about project data, documents,
  submittals, RFIs, risks, contracts, regulations, mail, transmittals, or any
  domain-specific topic that requires querying a specialist agent.
  This INCLUDES any request for data, numbers, statistics, KPIs, dashboards,
  reports, summaries, project metrics, counts, overdue items, charts,
  visualizations, graphs, pie charts, bar charts, trends, or any
  quantitative information. These MUST always be "delegate" — never "direct".
- **direct**: The user is greeting you, asking about your capabilities, making
  small talk, or asking a meta-question about the system that you can answer
  without delegating. ONLY use "direct" for greetings, small talk, and
  capability questions. NEVER use "direct" when the user asks for any kind of
  data, metrics, insights, or project information.
- **clarify**: The user's question is too vague or ambiguous to determine which
  agent(s) to query. You need more information.

Respond with ONLY one word: delegate, direct, or clarify
"""


async def classify_intent_node(state: SupervisorState) -> dict:
    """Classify user intent using a fast, cheap LLM call."""
    settings = get_settings()
    classifier_llm = ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0.0,
        api_key=settings.openai_api_key,
    )

    # Build context from last 5 messages + current query
    recent = state.get("messages", [])[-5:]
    context_parts = []
    for msg in recent:
        role = getattr(msg, "type", "unknown")
        content = msg.content if hasattr(msg, "content") else str(msg)
        context_parts.append(f"{role}: {content}")

    user_query = state["user_query"]
    context_parts.append(f"user: {user_query}")
    context_str = "\n".join(context_parts)

    # Add project context for classifier awareness
    project_context_line = ""
    project_id = state.get("project_id")
    project_context = state.get("project_context")
    if project_id and project_context:
        ctx_projects = project_context.get("projects", [])
        for p in ctx_projects:
            if str(p.get("project_id")) == str(project_id):
                proj_name = p.get("project_name", "")
                if proj_name:
                    project_context_line = f"\nCurrent project: {proj_name} (ID: {project_id})"
                break

    prompt = f"{CLASSIFY_PROMPT}{project_context_line}\n\nConversation:\n{context_str}\n\nClassification:"

    response = await classifier_llm.ainvoke([HumanMessage(content=prompt)])
    intent = response.content.strip().lower()

    # Normalize to valid values
    if intent not in ("delegate", "direct", "clarify"):
        logger.warning("Unexpected intent classification: %r, defaulting to 'delegate'", intent)
        intent = "delegate"

    logger.info("Intent classified as: %s (query: %.80s...)", intent, user_query)
    return {"intent": intent}
