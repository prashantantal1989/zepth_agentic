"""Build the LangGraph QA agent for the Document Register."""

from __future__ import annotations

from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent

from backend.agent.prompt import DOC_REGISTER_SYSTEM_PROMPT
from backend.auth.manager import AuthManager
from backend.tools.doc_register import create_doc_tools


def build_qa_graph(auth_manager: AuthManager, base_url: str, openai_api_key: str):
    """Return a compiled ReAct agent graph.

    Uses create_react_agent directly — no wrapper StateGraph needed
    for a single-agent system.
    """
    tools = create_doc_tools(auth_manager, base_url)

    llm = ChatOpenAI(
        model="gpt-4o",
        temperature=0.1,
        api_key=openai_api_key,
    )

    return create_react_agent(
        model=llm,
        tools=tools,
        prompt=DOC_REGISTER_SYSTEM_PROMPT,
    )
