"""Agent Registry — central coordination for multi-agent architecture.

Maps agent_type strings to their configuration (tools factory, system prompt, metadata).
Adding a new agent requires only adding an entry here (plus the tools/prompt files).
"""

from __future__ import annotations

import logging
from typing import Any

from langgraph.prebuilt import create_react_agent

from backend.agent.prompt import DOC_REGISTER_SYSTEM_PROMPT, build_project_aware_prompt
from backend.agent.submittal_prompt import SUBMITTAL_SYSTEM_PROMPT
from backend.agent.authority_approval_prompt import AUTHORITY_APPROVAL_SYSTEM_PROMPT
from backend.agent.rfi_prompt import RFI_SYSTEM_PROMPT
from backend.agent.risk_module_prompt import RISK_MODULE_SYSTEM_PROMPT
from backend.tools.doc_register import create_doc_tools
from backend.tools.submittal import create_submittal_tools
from backend.tools.authority_approval import create_authority_approval_tools
from backend.tools.rfi import create_rfi_tools
from backend.tools.risk_module import create_risk_module_tools

logger = logging.getLogger(__name__)

AGENT_REGISTRY: dict[str, dict[str, Any]] = {
    "doc_register": {
        "name": "Document Register",
        "description": "Query documents, reviews, and transmittals",
        "icon": "FileText",
        "create_tools": create_doc_tools,
        "base_prompt": DOC_REGISTER_SYSTEM_PROMPT,
    },
    "submittal": {
        "name": "Submittals",
        "description": "Query submittals, approvals, and ball-in-court",
        "icon": "ClipboardCheck",
        "create_tools": create_submittal_tools,
        "base_prompt": SUBMITTAL_SYSTEM_PROMPT,
    },
    "authority_approval": {
        "name": "Authority Approvals",
        "description": "Query approval trackers, permits, and NOCs",
        "icon": "Landmark",
        "create_tools": create_authority_approval_tools,
        "base_prompt": AUTHORITY_APPROVAL_SYSTEM_PROMPT,
    },
    "rfi": {
        "name": "RFI",
        "description": "Query RFIs, response workflows, and ball-in-court",
        "icon": "ClipboardList",
        "create_tools": create_rfi_tools,
        "base_prompt": RFI_SYSTEM_PROMPT,
    },
    "risk_module": {
        "name": "Risk Module",
        "description": "Query risk register, assessments, and scoring",
        "icon": "AlertTriangle",
        "create_tools": create_risk_module_tools,
        "base_prompt": RISK_MODULE_SYSTEM_PROMPT,
    },
}


def list_agents() -> list[dict[str, str]]:
    """Return agent metadata for the frontend dropdown.

    Returns a list of dicts with keys: id, name, description, icon.
    """
    return [
        {
            "id": agent_id,
            "name": config["name"],
            "description": config["description"],
            "icon": config["icon"],
        }
        for agent_id, config in AGENT_REGISTRY.items()
    ]


def build_agent(
    agent_type: str,
    auth: Any,
    base_url: str,
    llm: Any,
    projects: list[dict[str, Any]],
    project_id: str,
) -> Any:
    """Look up the registry, create tools, build a project-aware prompt, and return an agent.

    Raises KeyError if agent_type is not registered.
    """
    if agent_type not in AGENT_REGISTRY:
        raise KeyError(f"Unknown agent_type: {agent_type!r}")

    config = AGENT_REGISTRY[agent_type]

    # Create tools scoped to this user's auth
    tools = config["create_tools"](auth, base_url)

    # Build project-aware prompt using the agent's base prompt
    system_prompt = build_project_aware_prompt(
        projects, project_id, base_prompt=config["base_prompt"],
    )

    # Build a per-request agent (reuses the shared LLM instance)
    return create_react_agent(
        model=llm,
        tools=tools,
        prompt=system_prompt,
    )
