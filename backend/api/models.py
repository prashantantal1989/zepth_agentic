from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    query: str
    project_id: str
    history: list[dict[str, str]] = Field(default_factory=list)


class AgentChatRequest(BaseModel):
    """Request from the React app — includes the user's own Zepth JWT."""

    query: str
    project_id: str
    history: list[dict[str, str]] = Field(default_factory=list)
    token: str
    user_id: str
    client_id: str = ""
    agent_type: str = "doc_register"
    analysis_mode: Optional[str] = None


class ChatResponse(BaseModel):
    agent: str
    mode: str
    project_id: Optional[str]
    query: str
    response: dict[str, Any]


class KPIResponse(BaseModel):
    project_id: int
    timestamp: str
    kpis: dict[str, Any]


class DailyReportResponse(BaseModel):
    project_id: int
    timestamp: str
    kpis: dict[str, Any]


class AgentInfo(BaseModel):
    id: str
    name: str
    description: str
    icon: str


class AgentListResponse(BaseModel):
    agents: list[AgentInfo]


class HealthResponse(BaseModel):
    status: str
    authenticated: bool
    user_id: Optional[int] = None
    default_project_id: Optional[int] = None
