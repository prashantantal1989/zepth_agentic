"""Agent Registry — central coordination for multi-agent architecture.

Maps agent_type strings to their configuration (tools factory, system prompt, metadata).
Adding a new agent requires only adding an entry here (plus the tools/prompt files).
"""

from __future__ import annotations

import logging
from typing import Any

from langgraph.prebuilt import ToolNode, create_react_agent

from backend.agent.global_prompt import get_global_system_prompt, GLOBAL_FORMATTING_PROMPT, GLOBAL_CHART_PROMPT
from backend.agent.prompt import DOC_REGISTER_SYSTEM_PROMPT, build_project_aware_prompt, build_project_context_prompt, build_user_identity_prompt
from backend.agent.submittal_prompt import SUBMITTAL_SYSTEM_PROMPT
from backend.agent.authority_approval_prompt import AUTHORITY_APPROVAL_SYSTEM_PROMPT
from backend.agent.rfi_prompt import RFI_SYSTEM_PROMPT
from backend.agent.risk_module_prompt import RISK_MODULE_SYSTEM_PROMPT
from backend.agent.fidic_contract_prompt import FIDIC_SYSTEM_PROMPT
from backend.agent.dubai_building_code_prompt import DUBAI_BUILDING_CODE_SYSTEM_PROMPT
from backend.agent.green_building_prompt import GREEN_BUILDING_SYSTEM_PROMPT
from backend.agent.osh_code_prompt import OSH_CODE_SYSTEM_PROMPT
from backend.agent.mail_prompt import MAIL_SYSTEM_PROMPT
from backend.agent.transmittal_prompt import TRANSMITTAL_SYSTEM_PROMPT
from backend.agent.mechanical_spec_prompt import MECHANICAL_DESIGN_AUDIT_SYSTEM_PROMPT
from backend.agent.architectural_spec_prompt import ARCHITECTURE_DESIGN_AUDIT_SYSTEM_PROMPT
from backend.agent.electrical_spec_prompt import ELECTRICAL_DESIGN_AUDIT_SYSTEM_PROMPT
from backend.agent.ts_landscape_prompt import LANDSCAPE_DESIGN_AUDIT_SYSTEM_PROMPT
from backend.agent.ts_structure_prompt import STRUCTURAL_DESIGN_AUDIT_SYSTEM_PROMPT
from backend.agent.submittal_review_prompt import SUBMITTAL_REVIEW_SYSTEM_PROMPT
from backend.agent.rfi_review_prompt import RFI_REVIEW_SYSTEM_PROMPT
from backend.tools.doc_register import create_doc_tools
from backend.tools.submittal import create_submittal_tools
from backend.tools.authority_approval import create_authority_approval_tools
from backend.tools.rfi import create_rfi_tools
from backend.tools.risk_module import create_risk_module_tools
from backend.tools.fidic_contract import create_fidic_tools
from backend.tools.dubai_building_code import create_dubai_building_code_tools
from backend.tools.green_building import create_green_building_tools
from backend.tools.osh_code import create_osh_code_tools
from backend.tools.mail import create_mail_tools
from backend.tools.transmittal import create_transmittal_tools
from backend.tools.mechanical_spec import create_mechanical_spec_tools
from backend.tools.architectural_spec import create_architectural_spec_tools
from backend.tools.electrical_spec import create_electrical_spec_tools
from backend.tools.ts_landscape import create_ts_landscape_tools
from backend.tools.ts_structure import create_ts_structure_tools
from backend.tools.submittal_review import create_submittal_review_tools
from backend.tools.analysis_report import create_analysis_tools
from backend.agent.analysis_prompt import ANALYSIS_TOOL_PROMPT_ADDON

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
    "mail": {
        "name": "Mail",
        "description": "Query correspondence, threads, recipients, and attached documents",
        "icon": "Mail",
        "create_tools": create_mail_tools,
        "base_prompt": MAIL_SYSTEM_PROMPT,
    },
    "transmittal": {
        "name": "Transmittals",
        "description": "Query transmittals, document distribution, recipients, and delivery tracking",
        "icon": "Send",
        "create_tools": create_transmittal_tools,
        "base_prompt": TRANSMITTAL_SYSTEM_PROMPT,
    },
    "fidic_contract": {
        "name": "FIDIC Contract",
        "description": "Search and interpret FIDIC General Conditions of Contract",
        "icon": "BookOpen",
        "create_tools": create_fidic_tools,
        "base_prompt": FIDIC_SYSTEM_PROMPT,
        "tool_source": "rag",
    },
    "dubai_building_code": {
        "name": "Dubai Building Code",
        "description": "Search and interpret Dubai Building Code 2021 (Al Kode) regulations",
        "icon": "Building2",
        "create_tools": create_dubai_building_code_tools,
        "base_prompt": DUBAI_BUILDING_CODE_SYSTEM_PROMPT,
        "tool_source": "rag",
    },
    "green_building": {
        "name": "Green Building",
        "description": "Search Dubai Green Building Regulations & Specifications",
        "icon": "Leaf",
        "create_tools": create_green_building_tools,
        "base_prompt": GREEN_BUILDING_SYSTEM_PROMPT,
        "tool_source": "rag",
    },
    "osh_code": {
        "name": "OSH Code",
        "description": "Search India's Occupational Safety, Health and Working Conditions Code 2020",
        "icon": "HardHat",
        "create_tools": create_osh_code_tools,
        "base_prompt": OSH_CODE_SYSTEM_PROMPT,
        "tool_source": "rag",
    },
    "mechanical_spec": {
        "name": "Mechanical Spec",
        "description": "Search Mechanical Specification for HVAC, plumbing, fire fighting, and MEP systems",
        "icon": "Wrench",
        "create_tools": create_mechanical_spec_tools,
        "base_prompt": MECHANICAL_DESIGN_AUDIT_SYSTEM_PROMPT,
        "tool_source": "rag",
    },
    "architectural_spec": {
        "name": "Architectural Spec",
        "description": "Search Architectural & Interior Design Specifications for materials, finishes, openings, and construction requirements",
        "icon": "PenTool",
        "create_tools": create_architectural_spec_tools,
        "base_prompt": ARCHITECTURE_DESIGN_AUDIT_SYSTEM_PROMPT,
        "tool_source": "rag",
    },
    "electrical_spec": {
        "name": "Electrical Spec",
        "description": "Search Electrical Specifications for power systems, lighting, fire alarm, CCTV, IBMS, and communications",
        "icon": "Zap",
        "create_tools": create_electrical_spec_tools,
        "base_prompt": ELECTRICAL_DESIGN_AUDIT_SYSTEM_PROMPT,
        "tool_source": "rag",
    },
    "ts_landscape": {
        "name": "Landscape Spec",
        "description": "Search Landscape Specifications for pools, paving, planting, irrigation, and site furnishings",
        "icon": "Trees",
        "create_tools": create_ts_landscape_tools,
        "base_prompt": LANDSCAPE_DESIGN_AUDIT_SYSTEM_PROMPT,
        "tool_source": "rag",
    },
    "ts_structure": {
        "name": "Structure Spec",
        "description": "Search Structural Specifications for concrete, formwork, reinforcing steel, precast, and post tensioning",
        "icon": "Columns",
        "create_tools": create_ts_structure_tools,
        "base_prompt": STRUCTURAL_DESIGN_AUDIT_SYSTEM_PROMPT,
        "tool_source": "rag",
    },
    "submittal_review": {
        "name": "Submittal Review",
        "description": "Review uploaded submittal documents against project mechanical specifications",
        "icon": "Sparkles",
        "create_tools": create_submittal_review_tools,
        "base_prompt": SUBMITTAL_REVIEW_SYSTEM_PROMPT,
        "tool_source": "rag_vision",
    },
    "rfi_review": {
        "name": "RFI Review Assistant",
        "description": "Discuss AI-generated RFI reviews, clarify findings, suggest response text, and search project specifications",
        "icon": "Sparkles",
        "create_tools": create_submittal_review_tools,
        "base_prompt": RFI_REVIEW_SYSTEM_PROMPT,
        "tool_source": "rag_vision",
    },
}


AGENT_CATEGORIES: dict[str, list[str]] = {
    "domain": [
        "doc_register", "submittal", "authority_approval",
        "rfi", "risk_module", "mail", "transmittal",
    ],
    "compliance_rag": [
        "fidic_contract", "dubai_building_code", "green_building", "osh_code",
        "mechanical_spec", "architectural_spec", "electrical_spec",
        "ts_landscape", "ts_structure",
    ],
    "review": [
        "submittal_review",
        "rfi_review",
    ],
}


def get_agent_descriptions() -> dict[str, dict]:
    """Return ``{agent_id: {name, description, type}}`` for all agents.

    Used by the supervisor to build its agent catalog in the system prompt.
    """
    result = {}
    for agent_id, config in AGENT_REGISTRY.items():
        result[agent_id] = {
            "name": config["name"],
            "description": config["description"],
            "type": config.get("tool_source", "api"),
        }
    return result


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
    qdrant_client: Any = None,
    user_profile: dict[str, Any] | None = None,
    project_context: dict[str, Any] | None = None,
    selected_rag_agents: list[str] | None = None,
) -> Any:
    """Look up the registry, create tools, build a project-aware prompt, and return an agent.

    Raises KeyError if agent_type is not registered.
    """
    if agent_type not in AGENT_REGISTRY:
        raise KeyError(f"Unknown agent_type: {agent_type!r}")

    config = AGENT_REGISTRY[agent_type]

    # Create tools: RAG agents use qdrant_client, API agents use auth/base_url
    if config.get("tool_source") == "rag":
        tools = config["create_tools"](qdrant_client)
    elif config.get("tool_source") == "rag_vision":
        tools = config["create_tools"](qdrant_client, llm, selected_rag_agents=selected_rag_agents)
    else:
        tools = config["create_tools"](auth, base_url, projects=projects)
        # Add shared analysis tools for API-based agents
        shared_tools = create_analysis_tools(llm)
        tools = tools + shared_tools

    # Assemble prompt: global prefix → agent-specific → analysis addon → project list
    is_rag = config.get("tool_source") in ("rag", "rag_vision")

    # 1. Global prefix (all agents)
    global_prefix = get_global_system_prompt() + GLOBAL_FORMATTING_PROMPT

    # 2. Chart schema (API agents + submittal_review)
    if not is_rag or agent_type == "submittal_review":
        global_prefix += GLOBAL_CHART_PROMPT

    # 3. Agent-specific domain prompt (trimmed of duplicated global sections)
    assembled = global_prefix + "\n" + config["base_prompt"]

    # 4. Analysis addon (API agents only)
    if not is_rag:
        assembled += ANALYSIS_TOOL_PROMPT_ADDON

    # 5. User identity (all agents)
    assembled += build_user_identity_prompt(user_profile)

    # 6. Project context (rich) or project list (basic fallback)
    if project_context:
        system_prompt = build_project_context_prompt(
            project_context, project_id, base_prompt=assembled,
        )
    else:
        system_prompt = build_project_aware_prompt(
            projects, project_id, base_prompt=assembled,
        )

    # Wrap tools in a ToolNode with error handling so unexpected exceptions
    # surface as ToolMessages instead of crashing the agent.
    tool_node = ToolNode(tools, handle_tool_errors=True)

    # Build a per-request agent (reuses the shared LLM instance)
    return create_react_agent(
        model=llm,
        tools=tool_node,
        prompt=system_prompt,
    )
