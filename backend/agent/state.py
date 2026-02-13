from __future__ import annotations

from typing import Annotated, Optional, TypedDict

from langgraph.graph import add_messages


class AgentState(TypedDict):
    mode: str                                       # Always "qa"
    project_id: Optional[str]
    user_id: str
    user_query: Optional[str]
    target_agent: Optional[str]                     # Always "doc_register"
    messages: Annotated[list, add_messages]
    qa_response: Optional[dict]
