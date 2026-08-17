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
from backend.agent.submittal_review_prompt import build_system_prompt as build_submittal_review_prompt, REPORT_MODE_MARKDOWN
from backend.agent.rfi_review_prompt import RFI_REVIEW_SYSTEM_PROMPT
from backend.agent.drawing_review_prompt import DRAWING_REVIEW_SYSTEM_PROMPT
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
from backend.platforms.zepth_core.prompts.doc_register import CORE_DOC_REGISTER_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.transmittal import CORE_TRANSMITTAL_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.mail import CORE_MAIL_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.rfi import CORE_RFI_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.submittal import CORE_SUBMITTAL_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.authority_approval import CORE_APPROVAL_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.meeting_minutes import CORE_MEETING_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.inspections import CORE_INSPECTIONS_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.hse_audits import CORE_HSE_AUDITS_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.ncr import CORE_NCR_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.safety_violations import CORE_SAFETY_VIOLATIONS_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.site_instructions import CORE_SITE_INSTRUCTIONS_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.site_observations import CORE_SITE_OBSERVATIONS_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.material_inspections import CORE_MATERIAL_INSPECTIONS_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.incidents import CORE_INCIDENTS_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.activities import CORE_ACTIVITIES_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.site_materials import CORE_SITE_MATERIALS_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.site_photos import CORE_SITE_PHOTOS_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.issues import CORE_ISSUES_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.attendance import CORE_ATTENDANCE_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.timecards import CORE_TIMECARDS_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.toolbox_meetings import CORE_TOOLBOX_MEETINGS_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.daily_reports import CORE_DAILY_REPORTS_SYSTEM_PROMPT
from backend.platforms.zepth_core.tools.doc_register import create_core_doc_tools
from backend.platforms.zepth_core.tools.transmittal import create_core_transmittal_tools
from backend.platforms.zepth_core.tools.mail import create_core_mail_tools
from backend.platforms.zepth_core.tools.rfi import create_core_rfi_tools
from backend.platforms.zepth_core.tools.submittal import create_core_submittal_tools
from backend.platforms.zepth_core.tools.authority_approval import create_core_approval_tools
from backend.platforms.zepth_core.tools.meeting_minutes import create_core_meeting_tools
from backend.platforms.zepth_core.tools.inspections import create_core_inspections_tools
from backend.platforms.zepth_core.tools.hse_audits import create_core_hse_audits_tools
from backend.platforms.zepth_core.tools.ncr import create_core_ncr_tools
from backend.platforms.zepth_core.tools.safety_violations import create_core_safety_violations_tools
from backend.platforms.zepth_core.tools.site_instructions import create_core_site_instructions_tools
from backend.platforms.zepth_core.tools.site_observations import create_core_site_observations_tools
from backend.platforms.zepth_core.tools.material_inspections import create_core_material_inspections_tools
from backend.platforms.zepth_core.tools.incidents import create_core_incidents_tools
from backend.platforms.zepth_core.tools.activities import create_core_activities_tools
from backend.platforms.zepth_core.tools.site_materials import create_core_site_materials_tools
from backend.platforms.zepth_core.tools.site_photos import create_core_site_photos_tools
from backend.platforms.zepth_core.tools.issues import create_core_issues_tools
from backend.platforms.zepth_core.tools.attendance import create_core_attendance_tools
from backend.platforms.zepth_core.tools.timecards import create_core_timecards_tools
from backend.platforms.zepth_core.tools.toolbox_meetings import create_core_toolbox_meetings_tools
from backend.platforms.zepth_core.tools.daily_reports import create_core_daily_reports_tools
from backend.platforms.zepth_core.tools.risk import create_core_risk_tools
from backend.platforms.zepth_core.tools.tasks import create_core_tasks_tools
from backend.platforms.zepth_core.prompts.risk import CORE_RISK_SYSTEM_PROMPT
from backend.platforms.zepth_core.prompts.tasks import CORE_TASKS_SYSTEM_PROMPT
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
    "core_document_register": {
        "name": "Document Register",
        "description": "Query Zepth Core document register (Supabase)",
        "icon": "FileText",
        "create_tools": create_core_doc_tools,
        "base_prompt": CORE_DOC_REGISTER_SYSTEM_PROMPT,
    },
    "core_transmittal": {
        "name": "Core Transmittal",
        "description": "Query transmittals and document distribution on Zepth Core",
        "icon": "Send",
        "create_tools": create_core_transmittal_tools,
        "base_prompt": CORE_TRANSMITTAL_SYSTEM_PROMPT,
    },
    "core_mail_intelligence": {
        "name": "Core Mail Intelligence",
        "description": "Query project correspondence and email threads on Zepth Core",
        "icon": "Mail",
        "create_tools": create_core_mail_tools,
        "base_prompt": CORE_MAIL_SYSTEM_PROMPT,
    },
    "core_rfi": {
        "name": "Core RFI",
        "description": "Query RFIs, responses, and resolution status on Zepth Core",
        "icon": "HelpCircle",
        "create_tools": create_core_rfi_tools,
        "base_prompt": CORE_RFI_SYSTEM_PROMPT,
    },
    "core_submittal": {
        "name": "Core Submittal",
        "description": "Query submittals, approvals, and review responses on Zepth Core",
        "icon": "ClipboardCheck",
        "create_tools": create_core_submittal_tools,
        "base_prompt": CORE_SUBMITTAL_SYSTEM_PROMPT,
    },
    "core_authority_approval": {
        "name": "Core Authority Approval",
        "description": "Query regulatory approvals, permits, and NOCs on Zepth Core",
        "icon": "Landmark",
        "create_tools": create_core_approval_tools,
        "base_prompt": CORE_APPROVAL_SYSTEM_PROMPT,
    },
    "core_meeting_minutes": {
        "name": "Core Meeting Minutes",
        "description": "Query meeting minutes, attendees, and action items on Zepth Core",
        "icon": "CalendarDays",
        "create_tools": create_core_meeting_tools,
        "base_prompt": CORE_MEETING_SYSTEM_PROMPT,
    },
    # ── Quality & Safety ──────────────────────────────────────────────────────
    "core_inspections": {
        "name": "Inspections",
        "description": "Query site inspections, checklist results, and inspection status on Zepth Core",
        "icon": "ClipboardList",
        "create_tools": create_core_inspections_tools,
        "base_prompt": CORE_INSPECTIONS_SYSTEM_PROMPT,
    },
    "core_hse_audits": {
        "name": "HSE Audits",
        "description": "Query HSE audits, findings, scores, and audit schedules on Zepth Core",
        "icon": "ShieldCheck",
        "create_tools": create_core_hse_audits_tools,
        "base_prompt": CORE_HSE_AUDITS_SYSTEM_PROMPT,
    },
    "core_ncr": {
        "name": "NCR",
        "description": "Query Non-Conformance Reports, severity, and corrective actions on Zepth Core",
        "icon": "XCircle",
        "create_tools": create_core_ncr_tools,
        "base_prompt": CORE_NCR_SYSTEM_PROMPT,
    },
    "core_safety_violations": {
        "name": "Safety Violations",
        "description": "Query safety violations, types, and resolution status on Zepth Core",
        "icon": "AlertOctagon",
        "create_tools": create_core_safety_violations_tools,
        "base_prompt": CORE_SAFETY_VIOLATIONS_SYSTEM_PROMPT,
    },
    "core_site_instructions": {
        "name": "Site Instructions",
        "description": "Query site instructions, acknowledgements, and open directives on Zepth Core",
        "icon": "FileWarning",
        "create_tools": create_core_site_instructions_tools,
        "base_prompt": CORE_SITE_INSTRUCTIONS_SYSTEM_PROMPT,
    },
    "core_site_observations": {
        "name": "Site Observations",
        "description": "Query site observations, categories (positive/negative), and actions on Zepth Core",
        "icon": "ScanEye",
        "create_tools": create_core_site_observations_tools,
        "base_prompt": CORE_SITE_OBSERVATIONS_SYSTEM_PROMPT,
    },
    "core_material_inspections": {
        "name": "Material Inspections",
        "description": "Query material inspections, pass/fail results, and batch details on Zepth Core",
        "icon": "Package",
        "create_tools": create_core_material_inspections_tools,
        "base_prompt": CORE_MATERIAL_INSPECTIONS_SYSTEM_PROMPT,
    },
    "core_incidents": {
        "name": "Incidents",
        "description": "Query site incidents, severity, investigation status, and corrective actions on Zepth Core",
        "icon": "Siren",
        "create_tools": create_core_incidents_tools,
        "base_prompt": CORE_INCIDENTS_SYSTEM_PROMPT,
    },
    # ── Site Operations ───────────────────────────────────────────────────────
    "core_activities": {
        "name": "Activities",
        "description": "Query site activities, progress, discipline assignments, and schedules on Zepth Core",
        "icon": "Activity",
        "create_tools": create_core_activities_tools,
        "base_prompt": CORE_ACTIVITIES_SYSTEM_PROMPT,
    },
    "core_site_materials": {
        "name": "Site Materials",
        "description": "Query site material inventory, stock levels, and supplier info on Zepth Core",
        "icon": "Boxes",
        "create_tools": create_core_site_materials_tools,
        "base_prompt": CORE_SITE_MATERIALS_SYSTEM_PROMPT,
    },
    "core_site_photos": {
        "name": "Site Photos",
        "description": "Query site photos, albums, upload history, and tags on Zepth Core",
        "icon": "Camera",
        "create_tools": create_core_site_photos_tools,
        "base_prompt": CORE_SITE_PHOTOS_SYSTEM_PROMPT,
    },
    "core_issues": {
        "name": "Issues",
        "description": "Query project issues, priority, assignment, and resolution status on Zepth Core",
        "icon": "CircleAlert",
        "create_tools": create_core_issues_tools,
        "base_prompt": CORE_ISSUES_SYSTEM_PROMPT,
    },
    "core_attendance": {
        "name": "Attendance",
        "description": "Query daily site attendance, headcount, and contractor workforce data on Zepth Core",
        "icon": "Users",
        "create_tools": create_core_attendance_tools,
        "base_prompt": CORE_ATTENDANCE_SYSTEM_PROMPT,
    },
    "core_timecards": {
        "name": "Timecards",
        "description": "Query worker timecards, hours logged, and approval status on Zepth Core",
        "icon": "Clock",
        "create_tools": create_core_timecards_tools,
        "base_prompt": CORE_TIMECARDS_SYSTEM_PROMPT,
    },
    "core_toolbox_meetings": {
        "name": "Toolbox Meetings",
        "description": "Query toolbox meetings, safety briefing topics, and attendee records on Zepth Core",
        "icon": "Wrench",
        "create_tools": create_core_toolbox_meetings_tools,
        "base_prompt": CORE_TOOLBOX_MEETINGS_SYSTEM_PROMPT,
    },
    "core_daily_reports": {
        "name": "Daily Reports",
        "description": "Query daily site reports, manpower, weather, and activity summaries on Zepth Core",
        "icon": "BookOpen",
        "create_tools": create_core_daily_reports_tools,
        "base_prompt": CORE_DAILY_REPORTS_SYSTEM_PROMPT,
    },
    # Project Management
    "core_risk": {
        "name": "Risk Management",
        "description": "Query risk register, risk scoring, and mitigation actions on Zepth Core",
        "icon": "ShieldAlert",
        "create_tools": create_core_risk_tools,
        "base_prompt": CORE_RISK_SYSTEM_PROMPT,
    },
    "core_tasks": {
        "name": "Tasks",
        "description": "Query project tasks, todo items, checklists, and action items on Zepth Core",
        "icon": "CheckSquare",
        "create_tools": create_core_tasks_tools,
        "base_prompt": CORE_TASKS_SYSTEM_PROMPT,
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
        "base_prompt": build_submittal_review_prompt(REPORT_MODE_MARKDOWN),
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
    "drawing_review": {
        "name": "Drawing Review Agent",
        "description": "Compare and review construction drawings — primary vs reference, with spec cross-check via RAG",
        "icon": "FileSearch",
        "create_tools": create_submittal_review_tools,
        "base_prompt": DRAWING_REVIEW_SYSTEM_PROMPT,
        "tool_source": "rag_vision",
    },
}


AGENT_CATEGORIES: dict[str, list[str]] = {
    "domain": [
        "doc_register", "submittal", "authority_approval",
        "rfi", "risk_module", "mail", "transmittal",
    ],
    "core": [
        "core_document_register",
        "core_transmittal",
        "core_mail_intelligence",
        "core_rfi",
        "core_submittal",
        "core_authority_approval",
        "core_meeting_minutes",
        # Quality & Safety
        "core_inspections",
        "core_hse_audits",
        "core_ncr",
        "core_safety_violations",
        "core_site_instructions",
        "core_site_observations",
        "core_material_inspections",
        "core_incidents",
        # Site Operations
        "core_activities",
        "core_site_materials",
        "core_site_photos",
        "core_issues",
        "core_attendance",
        "core_timecards",
        "core_toolbox_meetings",
        "core_daily_reports",
        # Project Management
        "core_risk",
        "core_tasks",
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
