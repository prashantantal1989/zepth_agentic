from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request
from langchain_core.messages import AIMessage, HumanMessage

from backend.agent.registry import build_agent, list_agents
from backend.api.models import AgentChatRequest, AgentListResponse, ChatRequest, ChatResponse, DailyReportResponse, HealthResponse, KPIResponse, SupervisorChatRequest, SupervisorChatResponse
from backend.auth.user_token import UserTokenAuth
from backend.config import get_settings
from backend.services.daily_report import generate_daily_report, get_cached_report
from backend.tools.analysis_report import get_cached_report as get_cached_analysis_report
from backend.utils.chart_parser import extract_charts
from backend.services.kpi import compute_dashboard_kpis
from backend.services.projects import fetch_user_projects

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")


@router.get("/agents", response_model=AgentListResponse)
async def get_agents():
    """Return the list of available agents for the frontend dropdown."""
    return AgentListResponse(agents=list_agents())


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
        report_payload = None

        for msg in result_messages:
            # Collect tool calls from AI messages
            if hasattr(msg, "tool_calls") and msg.tool_calls:
                for tc in msg.tool_calls:
                    name = tc.get("name", "") if isinstance(tc, dict) else getattr(tc, "name", "")
                    args = tc.get("args", {}) if isinstance(tc, dict) else getattr(tc, "args", {})
                    tool_calls.append({"tool": name, "params": args})

            # Check ToolMessages for analysis report results
            if hasattr(msg, "type") and msg.type == "tool":
                content = msg.content if hasattr(msg, "content") else ""
                if isinstance(content, str) and '"type": "analysis_report"' in content:
                    import json as _json
                    try:
                        tool_result = _json.loads(content)
                        if tool_result.get("type") == "analysis_report" and tool_result.get("report_id"):
                            cached = get_cached_analysis_report(tool_result["report_id"])
                            if cached:
                                report_payload = cached
                    except (_json.JSONDecodeError, TypeError):
                        pass

        # Last message should be the final AI response
        if result_messages:
            last = result_messages[-1]
            response_text = last.content if hasattr(last, "content") else str(last)

        cleaned_text, charts = extract_charts(response_text)
        resp: dict = {"text": cleaned_text, "tool_calls": tool_calls}
        if charts:
            resp["charts"] = charts
        if report_payload:
            resp["report"] = report_payload

        return ChatResponse(
            agent="doc_register",
            mode="qa",
            project_id=body.project_id,
            query=body.query,
            response=resp,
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
    settings = get_settings()

    # Build per-request auth from the user's token
    user_auth = UserTokenAuth(
        token=body.token,
        user_id=int(body.user_id),
        base_url=base_url,
        client_id=body.client_id,
        subdomain=settings.zepth_subdomain,
    )

    # Validate agent_type
    try:
        # Fetch user's accessible projects
        projects = fetch_user_projects(user_auth)
        logger.info(
            "Fetched %d projects for agent prompt (user=%s, client=%s, agent=%s)",
            len(projects), body.user_id, body.client_id, body.agent_type,
        )

        # Build agent from registry (tools + prompt + LLM)
        agent = build_agent(
            agent_type=body.agent_type,
            auth=user_auth,
            base_url=base_url,
            llm=llm,
            projects=projects,
            project_id=body.project_id,
            qdrant_client=getattr(request.app.state, "qdrant_client", None),
        )
    except KeyError:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown agent_type: {body.agent_type!r}",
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
        report_payload = None

        for msg in result_messages:
            if hasattr(msg, "tool_calls") and msg.tool_calls:
                for tc in msg.tool_calls:
                    name = tc.get("name", "") if isinstance(tc, dict) else getattr(tc, "name", "")
                    args = tc.get("args", {}) if isinstance(tc, dict) else getattr(tc, "args", {})
                    tool_calls.append({"tool": name, "params": args})

            # Check ToolMessages for analysis report results
            if hasattr(msg, "type") and msg.type == "tool":
                content = msg.content if hasattr(msg, "content") else ""
                if isinstance(content, str) and '"type": "analysis_report"' in content:
                    import json as _json
                    try:
                        tool_result = _json.loads(content)
                        if tool_result.get("type") == "analysis_report" and tool_result.get("report_id"):
                            cached = get_cached_analysis_report(tool_result["report_id"])
                            if cached:
                                report_payload = cached
                    except (_json.JSONDecodeError, TypeError):
                        pass
                elif isinstance(content, dict) and content.get("type") == "analysis_report":
                    report_id = content.get("report_id")
                    if report_id:
                        cached = get_cached_analysis_report(report_id)
                        if cached:
                            report_payload = cached

        if result_messages:
            last = result_messages[-1]
            response_text = last.content if hasattr(last, "content") else str(last)

        cleaned_text, charts = extract_charts(response_text)
        resp: dict = {"text": cleaned_text, "tool_calls": tool_calls}
        if charts:
            resp["charts"] = charts
        if report_payload:
            resp["report"] = report_payload

        return ChatResponse(
            agent=body.agent_type,
            mode="qa",
            project_id=body.project_id,
            query=body.query,
            response=resp,
        )
    except Exception as exc:
        logger.exception("Agent chat invocation failed (agent=%s)", body.agent_type)
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/supervisor/chat", response_model=SupervisorChatResponse)
async def supervisor_chat(body: SupervisorChatRequest, request: Request):
    """Supervisor endpoint — single entry point that orchestrates all agents.

    Decomposes complex queries across multiple agents, executes them in parallel,
    and synthesizes unified responses. No agent_type needed — the supervisor routes
    automatically based on the query.
    """
    import time as _time

    from backend.supervisor.graph import build_supervisor_graph

    base_url = request.app.state.base_url
    llm = request.app.state.llm
    settings = get_settings()
    start_ms = int(_time.time() * 1000)

    # Build per-request auth from the user's token
    user_auth = UserTokenAuth(
        token=body.token,
        user_id=int(body.user_id),
        base_url=base_url,
        client_id=body.client_id,
        subdomain=settings.zepth_subdomain,
    )

    try:
        projects = fetch_user_projects(user_auth)
        logger.info(
            "Supervisor: fetched %d projects (user=%s, client=%s)",
            len(projects), body.user_id, body.client_id,
        )
    except Exception as exc:
        logger.exception("Failed to fetch projects for supervisor")
        raise HTTPException(status_code=500, detail=f"Project fetch failed: {exc}")

    # Build conversation history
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

    # Build and invoke supervisor graph
    try:
        supervisor_graph = build_supervisor_graph()

        initial_state = {
            "user_id": body.user_id,
            "project_id": body.project_id,
            "auth": user_auth,
            "base_url": base_url,
            "llm": llm,
            "projects": projects,
            "qdrant_client": getattr(request.app.state, "qdrant_client", None),
            "messages": messages,
            "user_query": body.query,
            "intent": None,
            "query_plan": None,
            "target_agents": [],
            "parallel_queries": [],
            "agent_responses": {},
            "agent_errors": {},
            "pending_followups": [],
            "followup_count": 0,
            "synthesis": None,
            "citations": [],
            "confidence": None,
            "execution_time_ms": 0,
        }

        result = await supervisor_graph.ainvoke(initial_state)

        elapsed_ms = int(_time.time() * 1000) - start_ms

        # Extract response text from final messages
        result_messages = result.get("messages", [])
        response_text = ""
        if result_messages:
            last = result_messages[-1]
            response_text = last.content if hasattr(last, "content") else str(last)

        cleaned_text, charts = extract_charts(response_text)
        resp: dict = {"text": cleaned_text}
        if charts:
            resp["charts"] = charts

        return SupervisorChatResponse(
            project_id=body.project_id,
            query=body.query,
            response=resp,
            confidence=result.get("confidence"),
            agents_consulted=result.get("target_agents", []),
            citations=result.get("citations", []),
            query_plan=result.get("query_plan"),
            errors=result.get("agent_errors", {}),
            execution_time_ms=elapsed_ms,
        )
    except Exception as exc:
        logger.exception("Supervisor chat invocation failed")
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/daily-report/{project_id}", response_model=DailyReportResponse)
async def get_daily_report(project_id: int, request: Request):
    """Return cached daily report. If none cached, compute a fresh one."""
    cached = get_cached_report(project_id)
    if cached:
        return DailyReportResponse(**cached)

    auth = request.app.state.auth_manager
    base_url = request.app.state.base_url
    llm = request.app.state.llm
    try:
        report = generate_daily_report(auth, base_url, project_id, llm)
        return DailyReportResponse(**report)
    except Exception as exc:
        logger.exception("Daily report generation failed")
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/daily-report/{project_id}", response_model=DailyReportResponse)
async def run_daily_report(project_id: int, request: Request):
    """Force recompute of the daily report (manual refresh)."""
    auth = request.app.state.auth_manager
    base_url = request.app.state.base_url
    llm = request.app.state.llm
    try:
        report = generate_daily_report(auth, base_url, project_id, llm)
        return DailyReportResponse(**report)
    except Exception as exc:
        logger.exception("Daily report generation failed")
        raise HTTPException(status_code=500, detail=str(exc))
