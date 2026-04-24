"""SupervisorState — typed state for the supervisor orchestration graph."""

from __future__ import annotations

from typing import Annotated, Optional, TypedDict

from langgraph.graph.message import add_messages


class SupervisorState(TypedDict):
    # Context
    user_id: str
    project_id: Optional[str]

    # Auth context (passed through for agent construction)
    auth: object
    base_url: str
    core_base_url: str          # URL for core_* agents (http://localhost:4000/api)
    agent_filter_prefix: Optional[str]  # e.g. "core_" restricts catalog to core_ agents
    llm: object
    projects: list
    project_context: Optional[dict]
    user_profile: Optional[dict]
    qdrant_client: object

    # Conversation
    messages: Annotated[list, add_messages]
    user_query: str

    # Planning
    intent: Optional[str]              # 'delegate' | 'direct' | 'clarify'
    query_plan: Optional[dict]         # {reasoning, queries[], synthesis_strategy}
    target_agents: list[str]
    parallel_queries: list[dict]       # [{agent, question, purpose}]

    # Execution
    agent_responses: dict              # {agent_id: response_text}
    agent_errors: dict                 # {agent_id: error_msg}
    pending_followups: list[dict]      # [{agent, question}]
    followup_count: int                # max 2

    # Analysis
    analysis_mode: Optional[str]

    # Output
    synthesis: Optional[str]
    citations: list[dict]              # [{agent, data_point, context}]
    confidence: Optional[str]          # 'high' | 'medium' | 'low'
    execution_time_ms: int
