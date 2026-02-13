from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.prebuilt import create_react_agent

from backend.agent.prompt import DOC_REGISTER_SYSTEM_PROMPT
from backend.api.models import AgentChatRequest, ChatRequest, ChatResponse, HealthResponse, KPIResponse
from backend.auth.user_token import UserTokenAuth
from backend.config import get_settings
from backend.services.kpi import compute_dashboard_kpis
from backend.tools.doc_register import create_doc_tools

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")


@router.get("/health", response_model=HealthResponse)
async def health(request: Request):
    auth = request.app.state.auth_manager
    settings = get_settings()
    return HealthResponse(
        status="ok",
        authenticated=auth.is_authenticated,
        user_id=auth.user_id,
        default_project_id=settings.default_project_id,
    )


@router.get("/kpis/{project_id}", response_model=KPIResponse)
async def get_kpis(project_id: int, request: Request):
    auth = request.app.state.auth_manager
    base_url = request.app.state.base_url
    try:
        result = compute_dashboard_kpis(auth, base_url, project_id)
        return KPIResponse(**result)
    except Exception as exc:
        logger.exception("KPI computation failed")
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/chat", response_model=ChatResponse)
async def chat(body: ChatRequest, request: Request):
    qa_graph = request.app.state.qa_graph
    auth = request.app.state.auth_manager

    # Build LangChain messages from history + current query
    messages = []
    for entry in body.history:
        if isinstance(entry, dict):
            role = entry.get("role", "")
            content = entry.get("content", "")
        else:
            continue
        if role == "user":
            messages.append(HumanMessage(content=content))
        elif role == "assistant":
            messages.append(AIMessage(content=content))
    messages.append(HumanMessage(content=body.query))

    try:
        # create_react_agent graph takes {"messages": [...]} and returns {"messages": [...]}
        result = await qa_graph.ainvoke({"messages": messages})

        # Extract the final AI response from messages
        result_messages = result.get("messages", [])
        response_text = ""
        tool_calls = []

        for msg in result_messages:
            # Collect tool calls from AI messages
            if hasattr(msg, "tool_calls") and msg.tool_calls:
                for tc in msg.tool_calls:
                    name = tc.get("name", "") if isinstance(tc, dict) else getattr(tc, "name", "")
                    args = tc.get("args", {}) if isinstance(tc, dict) else getattr(tc, "args", {})
                    tool_calls.append({"tool": name, "params": args})

        # Last message should be the final AI response
        if result_messages:
            last = result_messages[-1]
            response_text = last.content if hasattr(last, "content") else str(last)

        return ChatResponse(
            agent="doc_register",
            mode="qa",
            project_id=body.project_id,
            query=body.query,
            response={"text": response_text, "tool_calls": tool_calls},
        )
    except Exception as exc:
        logger.exception("Chat invocation failed")
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/agent/chat", response_model=ChatResponse)
async def agent_chat(body: AgentChatRequest, request: Request):
    """Chat endpoint that uses the calling user's own Zepth JWT token.

    This is the endpoint called by the React frontend. Each request carries the
    user's token so the agent queries data the user has access to.
    """
    base_url = request.app.state.base_url
    llm = request.app.state.llm

    # Build per-request auth from the user's token
    user_auth = UserTokenAuth(
        token=body.token,
        user_id=int(body.user_id),
        base_url=base_url,
    )

    # Create tools scoped to this user's auth
    tools = create_doc_tools(user_auth, base_url)

    # Build a per-request agent (reuses the shared LLM instance)
    agent = create_react_agent(
        model=llm,
        tools=tools,
        prompt=DOC_REGISTER_SYSTEM_PROMPT,
    )

    # Build LangChain messages from history + current query
    messages = []
    for entry in body.history:
        if isinstance(entry, dict):
            role = entry.get("role", "")
            content = entry.get("content", "")
        else:
            continue
        if role == "user":
            messages.append(HumanMessage(content=content))
        elif role == "assistant":
            messages.append(AIMessage(content=content))
    messages.append(HumanMessage(content=body.query))

    try:
        result = await agent.ainvoke({"messages": messages})

        result_messages = result.get("messages", [])
        response_text = ""
        tool_calls = []

        for msg in result_messages:
            if hasattr(msg, "tool_calls") and msg.tool_calls:
                for tc in msg.tool_calls:
                    name = tc.get("name", "") if isinstance(tc, dict) else getattr(tc, "name", "")
                    args = tc.get("args", {}) if isinstance(tc, dict) else getattr(tc, "args", {})
                    tool_calls.append({"tool": name, "params": args})

        if result_messages:
            last = result_messages[-1]
            response_text = last.content if hasattr(last, "content") else str(last)

        return ChatResponse(
            agent="doc_register",
            mode="qa",
            project_id=body.project_id,
            query=body.query,
            response={"text": response_text, "tool_calls": tool_calls},
        )
    except Exception as exc:
        logger.exception("Agent chat invocation failed")
        raise HTTPException(status_code=500, detail=str(exc))
