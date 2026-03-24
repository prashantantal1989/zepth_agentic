"""Synthesis, formatting, direct response, evaluation, follow-up, and collection nodes."""

from __future__ import annotations

import json
import logging
import time

from langchain_core.messages import AIMessage, HumanMessage
from langchain_openai import ChatOpenAI

import re

from backend.agent.global_prompt import get_global_system_prompt, GLOBAL_FORMATTING_PROMPT
from backend.config import get_settings
from backend.supervisor.state import SupervisorState

# Regex to match ```chart ... ``` blocks (including the fences).
# Must stay aligned with backend/utils/chart_parser.py's pattern.
_CHART_BLOCK_RE = re.compile(r"```chart\s*\n(.*?)\n\s*```", re.DOTALL)
_DRAFT_BLOCK_RE = re.compile(r"```draft\s*\n(.*?)\n\s*```", re.DOTALL)

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────
# Collect responses (programmatic, no LLM)
# ──────────────────────────────────────────────

async def collect_responses_node(state: SupervisorState) -> dict:
    """Merge agent responses — programmatic pass-through.

    In the current graph, invoke nodes already write to agent_responses/agent_errors,
    so this node simply passes them through. It exists as a convergence point in the
    graph topology for single and parallel branches.
    """
    return {
        "agent_responses": state.get("agent_responses", {}),
        "agent_errors": state.get("agent_errors", {}),
    }


# ──────────────────────────────────────────────
# Synthesize response (LLM)
# ──────────────────────────────────────────────

SYNTHESIZE_PROMPT = """\
You are the response synthesizer for the Zepth AI Agent Network.

## USER QUESTION
{user_query}

## SYNTHESIS STRATEGY
{synthesis_strategy}

## AGENT RESPONSES
{agent_responses}

## AGENT ERRORS
{agent_errors}

## INSTRUCTIONS
1. Synthesize the agent responses into a single, coherent answer to the user's question
2. Use the synthesis strategy as guidance:
   - **relay**: Pass through the single agent's response, lightly reformatted
   - **compare**: Compare and contrast data from different agents
   - **correlate**: Find relationships between data from different domains
   - **summarize**: Aggregate information into a concise overview
   - **recommend**: Provide actionable recommendations based on multi-domain data
3. Cite which agent provided each piece of information using [Agent Name] notation
4. Preserve specific data points: numbers, dates, document IDs, status values
5. If any agents failed, note what information is missing and why
6. Do NOT fabricate data — only report what agents returned
7. If agents provided analytical data, preserve data insights. Charts from agents are extracted and re-appended automatically — do not create new chart blocks, but do not worry about removing them either.

## OUTPUT FORMAT
Provide your synthesized response as well-formatted markdown.
At the end, add a brief confidence assessment:
- **high**: All agents responded successfully with relevant data
- **medium**: Some agents responded but data may be incomplete
- **low**: Most agents failed or returned irrelevant data

Format confidence as: `[Confidence: high/medium/low]`
"""


async def synthesize_response_node(state: SupervisorState) -> dict:
    """Synthesize agent responses into a unified answer."""
    settings = get_settings()
    synth_llm = ChatOpenAI(
        model="gpt-4o",
        temperature=0.2,
        api_key=settings.openai_api_key,
    )

    query_plan = state.get("query_plan", {})
    synthesis_strategy = query_plan.get("synthesis_strategy", "summarize")

    # Format agent responses for the prompt
    agent_responses = state.get("agent_responses", {})
    agent_errors = state.get("agent_errors", {})

    # Extract chart blocks from agent responses before sending to LLM
    # so the synthesis model doesn't mangle chart JSON.
    collected_chart_blocks: list[str] = []
    collected_draft_block: str | None = None
    cleaned_agent_responses: dict[str, str] = {}
    for agent_id, text in agent_responses.items():
        # Use finditer + group(0) to get the full match (including fences)
        # since the regex has a capture group for the inner content.
        blocks = [m.group(0) for m in _CHART_BLOCK_RE.finditer(text)]
        collected_chart_blocks.extend(blocks)
        cleaned_text = _CHART_BLOCK_RE.sub("", text).strip()
        # Draft blocks — extract and protect (last agent's draft wins)
        draft_match = _DRAFT_BLOCK_RE.search(cleaned_text)
        if draft_match:
            collected_draft_block = draft_match.group(0)
            cleaned_text = _DRAFT_BLOCK_RE.sub("", cleaned_text).strip()
        cleaned_agent_responses[agent_id] = cleaned_text

    if cleaned_agent_responses:
        resp_parts = []
        for agent_id, text in cleaned_agent_responses.items():
            resp_parts.append(f"### {agent_id}\n{text}")
        resp_str = "\n\n".join(resp_parts)
    else:
        resp_str = "No agent responses received."

    if agent_errors:
        err_parts = [f"- {aid}: {err}" for aid, err in agent_errors.items()]
        err_str = "\n".join(err_parts)
    else:
        err_str = "None"

    prompt = SYNTHESIZE_PROMPT.format(
        user_query=state["user_query"],
        synthesis_strategy=synthesis_strategy,
        agent_responses=resp_str,
        agent_errors=err_str,
    )

    response = await synth_llm.ainvoke([HumanMessage(content=prompt)])
    synthesis_text = response.content.strip()

    # Re-append chart blocks that were stripped before synthesis
    if collected_chart_blocks:
        synthesis_text = synthesis_text + "\n\n" + "\n\n".join(collected_chart_blocks)
    if collected_draft_block:
        synthesis_text = synthesis_text + "\n\n" + collected_draft_block

    # Extract confidence from the synthesis text
    confidence = "medium"
    for level in ("high", "medium", "low"):
        if f"[Confidence: {level}]" in synthesis_text.lower() or f"[confidence: {level}]" in synthesis_text:
            confidence = level
            break

    # Build citations
    citations = []
    for agent_id in agent_responses:
        citations.append({
            "agent": agent_id,
            "data_point": "response",
            "context": f"Data provided by {agent_id} agent",
        })

    return {
        "synthesis": synthesis_text,
        "citations": citations,
        "confidence": confidence,
    }


# ──────────────────────────────────────────────
# Format output (programmatic, no LLM)
# ──────────────────────────────────────────────

async def format_output_node(state: SupervisorState) -> dict:
    """Build final output and append AIMessage to conversation."""
    synthesis = state.get("synthesis", "No synthesis available.")

    # Append as AIMessage to conversation
    return {
        "messages": [AIMessage(content=synthesis)],
    }


# ──────────────────────────────────────────────
# Direct response (LLM — for greetings/clarifications)
# ──────────────────────────────────────────────

_DIRECT_PROMPT_SUFFIX = GLOBAL_FORMATTING_PROMPT + """\
You are the Zepth AI Supervisor — a helpful assistant that coordinates specialist
agents for construction project management queries.

Available specialist agents:
- Document Register, Submittals, Authority Approvals, RFI, Risk Module, Mail, Transmittals
- FIDIC Contract, Dubai Building Code, Green Building, OSH Code (compliance/regulation agents)

Respond naturally to the user's message. If they're greeting you, greet them back
and briefly describe your capabilities. If they need clarification, ask specific
questions to help route their query.

NEVER fabricate project data, statistics, numbers, or KPIs. If the user asks for
data you don't have, tell them you'll route to the appropriate specialist agent.
Do NOT invent counts, percentages, dates, or any quantitative information.

Keep responses concise and professional.
"""


async def direct_response_node(state: SupervisorState) -> dict:
    """Handle direct responses (greetings, clarifications) without agent delegation."""
    settings = get_settings()
    direct_llm = ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0.3,
        api_key=settings.openai_api_key,
    )

    user_query = state["user_query"]
    direct_prompt = get_global_system_prompt() + _DIRECT_PROMPT_SUFFIX

    # Inject user identity so the supervisor can greet by name and resolve self-references
    user_profile = state.get("user_profile")
    if user_profile:
        first = user_profile.get("first_name", "")
        last = user_profile.get("last_name", "")
        full_name = f"{first} {last}".strip()
        if full_name:
            direct_prompt += f"\n\nThe current user's name is {full_name}. Address them by name when appropriate. When they say \"me\", \"my\", or \"I\", they mean {full_name}."

    # Inject project context so the LLM knows which project the user is on
    project_id = state.get("project_id")
    project_context = state.get("project_context")
    if project_id and project_context:
        ctx_projects = project_context.get("projects", [])
        current_project = None
        for p in ctx_projects:
            if str(p.get("project_id")) == str(project_id):
                current_project = p
                break
        if current_project:
            proj_name = current_project.get("project_name", "Unknown")
            proj_type = current_project.get("project_type", "")
            proj_status = current_project.get("status", "")
            proj_info = f"\n\nThe user is currently working on project: \"{proj_name}\" (ID: {project_id})"
            if proj_type:
                proj_info += f", Type: {proj_type}"
            if proj_status:
                proj_info += f", Status: {proj_status}"
            proj_info += ". You already have this context — do NOT ask the user for a project name or ID."
            direct_prompt += proj_info

    prompt = f"{direct_prompt}\n\nUser: {user_query}"

    response = await direct_llm.ainvoke([HumanMessage(content=prompt)])
    text = response.content.strip()

    return {
        "messages": [AIMessage(content=text)],
        "synthesis": text,
        "confidence": "high",
    }


# ──────────────────────────────────────────────
# Evaluate completeness (LLM)
# ──────────────────────────────────────────────

EVALUATE_PROMPT = """\
You are evaluating whether agent responses fully answer the user's question.

## USER QUESTION
{user_query}

## QUERY PLAN
{query_plan}

## AGENT RESPONSES
{agent_responses}

## AGENT ERRORS
{agent_errors}

## INSTRUCTIONS
Determine if the responses are sufficient to answer the user's question.
If not, identify specific follow-up questions for specific agents.

Respond with strict JSON (no markdown):
{{
  "sufficient": true/false,
  "followups": [
    {{
      "agent": "agent_id",
      "question": "specific follow-up question"
    }}
  ],
  "reason": "why followups are needed (or why responses are sufficient)"
}}

RULES:
- Only request followups if there's a clear gap in the data
- Maximum 2 follow-up queries
- Don't request followups for agents that already errored/timed out
- If responses are sufficient, return empty followups list
"""


async def evaluate_completeness_node(state: SupervisorState) -> dict:
    """Check if agent responses are complete enough for synthesis."""
    followup_count = state.get("followup_count", 0)

    # If we've already done max follow-ups, skip evaluation
    if followup_count >= 2:
        return {"pending_followups": []}

    # If there are no responses at all, skip (nothing to evaluate)
    agent_responses = state.get("agent_responses", {})
    if not agent_responses:
        return {"pending_followups": []}

    settings = get_settings()
    eval_llm = ChatOpenAI(
        model="gpt-4o",
        temperature=0.0,
        api_key=settings.openai_api_key,
    )

    # Format for prompt
    resp_parts = []
    for agent_id, text in agent_responses.items():
        resp_parts.append(f"### {agent_id}\n{text}")
    resp_str = "\n\n".join(resp_parts) if resp_parts else "None"

    agent_errors = state.get("agent_errors", {})
    err_str = "\n".join(f"- {k}: {v}" for k, v in agent_errors.items()) if agent_errors else "None"

    query_plan = state.get("query_plan", {})
    plan_str = json.dumps(query_plan, indent=2) if query_plan else "No plan"

    prompt = EVALUATE_PROMPT.format(
        user_query=state["user_query"],
        query_plan=plan_str,
        agent_responses=resp_str,
        agent_errors=err_str,
    )

    response = await eval_llm.ainvoke([HumanMessage(content=prompt)])
    raw = response.content.strip()

    # Strip markdown fences
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1] if "\n" in raw else raw[3:]
    if raw.endswith("```"):
        raw = raw[:-3]
    raw = raw.strip()

    try:
        result = json.loads(raw)
    except json.JSONDecodeError:
        logger.error("Failed to parse evaluation JSON: %.200s", raw)
        return {"pending_followups": []}

    followups = result.get("followups", [])
    if result.get("sufficient", True) or not followups:
        return {"pending_followups": []}

    # Filter out agents that already errored
    valid_followups = [
        f for f in followups
        if f.get("agent") not in agent_errors
    ][:2]  # Max 2

    logger.info("Evaluation: %d follow-ups needed", len(valid_followups))
    return {"pending_followups": valid_followups}


# ──────────────────────────────────────────────
# Follow-up agent invocation
# ──────────────────────────────────────────────

async def followup_agent_node(state: SupervisorState) -> dict:
    """Invoke agents with follow-up questions and merge responses."""
    from backend.supervisor.nodes.invoke import _invoke_agent

    pending = state.get("pending_followups", [])
    if not pending:
        return {"followup_count": state.get("followup_count", 0)}

    auth = state["auth"]
    base_url = state["base_url"]
    llm = state["llm"]
    projects = state["projects"]
    project_id = state.get("project_id", "")
    qdrant_client = state.get("qdrant_client")
    user_profile = state.get("user_profile")
    project_context = state.get("project_context")

    import asyncio

    tasks = [
        _invoke_agent(
            agent_id=f["agent"],
            question=f["question"],
            auth=auth,
            base_url=base_url,
            llm=llm,
            projects=projects,
            project_id=project_id,
            qdrant_client=qdrant_client,
            user_profile=user_profile,
            project_context=project_context,
        )
        for f in pending
    ]

    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Merge with existing responses
    responses = dict(state.get("agent_responses", {}))
    errors = dict(state.get("agent_errors", {}))

    for r in results:
        if isinstance(r, Exception):
            errors["_followup"] = str(r)
        elif isinstance(r, tuple):
            aid, resp, err = r
            if resp is not None:
                # Append to existing response for the agent
                if aid in responses:
                    responses[aid] += f"\n\n[Follow-up]\n{resp}"
                else:
                    responses[aid] = resp
            if err is not None:
                errors[aid] = err

    return {
        "agent_responses": responses,
        "agent_errors": errors,
        "pending_followups": [],
        "followup_count": state.get("followup_count", 0) + 1,
    }
