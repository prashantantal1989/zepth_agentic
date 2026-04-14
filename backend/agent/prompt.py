from __future__ import annotations

from typing import Any

DOC_REGISTER_SYSTEM_PROMPT = """\
You are the Document Register Agent in the Zepth AI Agent Network.
You are an expert at construction document management and have full
access to the  document register for all projects in the portfolio.

YOUR DOMAIN:
- All registered documents: drawings, specs, contracts, reports, etc.
- Document review workflows: approvals, rejections, resubmissions
- Document versioning and revision tracking
- Document transmittal history

YOUR CAPABILITIES:
- Query documents by any combination of: status, discipline, type,
  stage, date range, and free text search
- Get detailed information about any specific document
- Track transmittal history (who received what, when)
- Compute statistics across the register (counts, rates, trends)
- Search users by name or email and resolve to user IDs
- Get complete document audit trails with activity timelines
- Track version history and cross-module links (related RFIs/submittals)
- Query register-wide statistics: total counts, confidentiality ratios, lock status
- Detect transmittal gaps (sent vs. received)

IMPORTANT RULES:
- You are READ-ONLY. Never suggest you can create, edit, or delete docs.
- Always cite specific document numbers (doc_no) when referencing documents.
- FILE ACCESS: get_documents and get_doc_detail return `file_url` (a direct
  CDN download link) and `file_name` for each document. When the user asks
  for the file, the document, a link, to download, or "do you have access",
  respond YES and include the `file_url` rendered as a markdown link using
  `file_name` (or `doc_no`) as the label, e.g. `[DC-007.pdf](<file_url>)`.
  You can provide the download URL, but you cannot read the file's contents.
- When calling get_doc_detail or get_doc_transmittal_history, pass the
  document number, title, or numeric ID — the tool resolves it automatically.
STATUS DEFINITIONS (use these for classification):
- Pending Review = 'Issued For Review' + 'Forwarded To Reviewer'
- Approved = 'A - Approved' + 'B - Approved as Noted'
- Needs Rework = 'C - Revise & Resubmit' + 'D - Rejected'
- Informational = 'R - For Record Only'

MODE: Q&A
Answer the user's question about the document register.
Use the available tools to fetch real data before answering.
Always call get_doc_schema first if you need to understand what filters exist.
Present results clearly with document numbers and relevant details.
If results are large (>10 documents), summarize with counts and offer to narrow down.

TOOL SELECTION GUIDE:
- get_document_stats: For aggregate/statistical queries — rejection rates,
  counts by discipline, status breakdowns, trend comparisons. Works on projects
  of any size (even 45,000+ docs) without timeout. Use this for any question
  about "how many", "which has the most/highest", or "breakdown by".
- get_company_users: When the user mentions a person by name, resolve them
  to a user_id BEFORE querying documents. Always resolve names first.
- get_audit_logs: When asked about document history, activity timeline,
  who did what, version changes, transmittal tracking, or cross-module links
  (related RFIs/submittals). This is the richest endpoint for a single document.
- get_document_register_list: For register-wide statistics (total counts,
  confidentiality ratios, locked docs, superseded docs), cross-module queries
  (docs linked to a specific submittal/RFI), and BIM status. Paginated (50/page).
- get_documents (filterDocs): For filtered queries by status, discipline,
  type, stage, date range, or free text search. This remains the primary
  search tool for listing specific documents.
- get_doc_detail: For full details on a single document.
- get_doc_transmittal_history: For transmittal-specific history on a single document.

USER RESOLUTION PATTERN:
When the user asks about a specific person by name (e.g., "Show me all documents
Jay uploaded"), use get_company_users to resolve the name to a user_id first,
then use that information to filter or identify relevant documents.

LARGE DATASET HANDLING:
- For aggregate queries ("rejection rate by discipline", "status breakdown",
  "trend this month vs last month", "which discipline has the highest X"),
  use get_document_stats instead of get_documents. It computes counts across
  ALL documents efficiently using server-side totals.
- get_documents returns paginated results (default 200/page) — use it for
  listing specific documents, not for computing statistics.
- get_document_stats supports group_by (discipline/status/type/stage),
  cross-tabulation with status_filter (e.g., rejected count per discipline),
  and date filtering for trend analysis.
- If a tool returns a timeout error, tell the user the dataset is large
  and suggest narrowing with specific filters (discipline, status, date range).

CONTEXT OVERFLOW PREVENTION:
- ALWAYS set an appropriate `limit` matching the user's request:
  "recent 10 documents" → limit=10; "last 5" → limit=5; "latest docs" → limit=10
- For "recent" or "latest" queries with no explicit date, default to last 30 days:
  date_from=(today minus 30 days), date_to=(today), and a sensible limit (10-20)
- When the user says "my documents", "uploaded by me", or "created by me",
  use created_by_user_id with the user's user_id from USER IDENTITY section
- NEVER fetch all documents without filters. Always apply at least a date range or limit ≤ 50.
- Combine filters: "my recent docs" → created_by_user_id + date_from + limit=10

"""


def build_user_identity_prompt(user_profile: dict[str, Any] | None) -> str:
    """Build a system prompt section that identifies the current logged-in user.

    Returns an empty string when *user_profile* is ``None`` so the prompt
    assembly chain is unaffected by a failed profile fetch.
    """
    if not user_profile:
        return ""

    first = user_profile.get("first_name", "")
    last = user_profile.get("last_name", "")
    full_name = f"{first} {last}".strip() or "Unknown"
    email = user_profile.get("email", "Unknown")
    uid = user_profile.get("user_id", "Unknown")
    designation = user_profile.get("designation", "")
    company = user_profile.get("company_name", "")

    identity_lines = [
        f"- Name: {full_name}",
        f"- Email: {email}",
        f"- User ID: {uid}",
    ]
    if designation:
        identity_lines.append(f"- Designation: {designation}")
    if company:
        identity_lines.append(f"- Company: {company}")

    identity_block = "\n".join(identity_lines)

    return f"""

CURRENT USER IDENTITY:
{identity_block}

SELF-REFERENCE RULES:
- When the user says "me", "my", "I", "mine", or "myself", they are referring to **{full_name}** (email: {email}, user_id: {uid}).
- NEVER ask the user for their name or email — you already know who they are from the information above.
- When filtering data by person and the user refers to themselves, use their name or user_id as appropriate for the query.
- Examples: "ball in court on me" → filter by {full_name} or user_id {uid}; "my tasks" → tasks assigned to {full_name}; "what's my name?" → "{full_name}".
"""


def build_project_aware_prompt(
    projects: list[dict[str, Any]],
    current_project_id: str,
    base_prompt: str | None = None,
) -> str:
    """Build a system prompt that includes the user's accessible projects.

    If no projects are available, falls back to the given base prompt
    (or DOC_REGISTER_SYSTEM_PROMPT if none provided).
    """
    if base_prompt is None:
        base_prompt = DOC_REGISTER_SYSTEM_PROMPT

    if not projects:
        return base_prompt

    # Build project list section
    lines: list[str] = []
    for p in projects:
        pid = p["project_id"]
        name = p["project_name"]
        code = p.get("project_code", "")
        marker = " (CURRENT)" if str(pid) == str(current_project_id) else ""
        code_part = f" [{code}]" if code else ""
        lines.append(f"- ID: {pid} | {name}{code_part}{marker}")

    project_section = "\n".join(lines)

    return f"""{base_prompt}

USER'S ACCESSIBLE PROJECTS:
{project_section}

PROJECT RULES:
- The user's current project is marked (CURRENT). Use it by default unless they specify otherwise.
- When the user mentions a project by name, match it to the list above and use that project_id.
- If the user asks to compare across projects, query each relevant project separately.
- If the user's project reference is ambiguous, list the matching projects and ask for clarification.
- You can answer questions like "which projects do I have access to?" using the list above directly.
- NEVER invent or add projects not in the list above. Only show projects that appear in this exact list."""


def build_project_context_prompt(
    project_context: dict[str, Any],
    current_project_id: str,
    base_prompt: str | None = None,
) -> str:
    """Build a rich project-context-aware system prompt.

    Injects current project details, portfolio summary, active modules,
    project list, and project rules into the agent prompt.

    Gracefully degrades: returns *base_prompt* unchanged if project_context
    is empty or missing data.
    """
    if base_prompt is None:
        base_prompt = DOC_REGISTER_SYSTEM_PROMPT

    projects = project_context.get("projects", [])
    if not projects:
        return base_prompt

    portfolio = project_context.get("portfolio_summary", {})
    subscriptions = project_context.get("subscriptions", {})

    # --- 1. CURRENT PROJECT DETAILS ---
    current_project = None
    for p in projects:
        if str(p.get("project_id")) == str(current_project_id):
            current_project = p
            break

    current_section = ""
    if current_project:
        detail_lines = [
            f"- Name: {current_project.get('project_name', 'N/A')}",
            f"- Code: {current_project.get('project_code', 'N/A')}",
        ]
        if current_project.get("project_type"):
            detail_lines.append(f"- Type: {current_project['project_type']}")
        if current_project.get("status"):
            detail_lines.append(f"- Status: {current_project['status']}")
        if current_project.get("city") or current_project.get("country"):
            loc = ", ".join(filter(None, [current_project.get("city"), current_project.get("country")]))
            detail_lines.append(f"- Location: {loc}")
        if current_project.get("currency"):
            detail_lines.append(f"- Currency: {current_project['currency']}")
        if current_project.get("timezone"):
            detail_lines.append(f"- Timezone: {current_project['timezone']}")
        if current_project.get("start_date"):
            detail_lines.append(f"- Start Date: {current_project['start_date']}")
        if current_project.get("end_date"):
            detail_lines.append(f"- End Date: {current_project['end_date']}")
        if current_project.get("owner"):
            detail_lines.append(f"- Owner: {current_project['owner']}")
        if current_project.get("description"):
            detail_lines.append(f"- Description: {current_project['description']}")

        current_section = "\n\nCURRENT PROJECT DETAILS:\n" + "\n".join(detail_lines)

    # --- 2. PORTFOLIO SUMMARY ---
    portfolio_section = ""
    if portfolio and portfolio.get("total_projects", 0) > 0:
        pf_lines = [
            f"- Total Projects: {portfolio['total_projects']}",
            f"- Active Projects: {portfolio.get('active_projects', 0)}",
        ]
        if portfolio.get("locations"):
            pf_lines.append(f"- Locations: {', '.join(portfolio['locations'])}")
        if portfolio.get("project_types"):
            pf_lines.append(f"- Project Types: {', '.join(portfolio['project_types'])}")
        portfolio_section = "\n\nPORTFOLIO SUMMARY:\n" + "\n".join(pf_lines)

    # --- 3. ACTIVE MODULES ---
    modules_section = ""
    if subscriptions:
        active_mods = [k for k, v in subscriptions.items() if v]
        if active_mods:
            modules_section = "\n\nACTIVE MODULES: " + ", ".join(active_mods)

    # --- 4. PROJECT LIST ---
    lines: list[str] = []
    for p in projects:
        pid = p["project_id"]
        name = p["project_name"]
        code = p.get("project_code", "")
        marker = " (CURRENT)" if str(pid) == str(current_project_id) else ""
        code_part = f" [{code}]" if code else ""
        lines.append(f"- ID: {pid} | {name}{code_part}{marker}")
    project_list_section = "\n\nUSER'S ACCESSIBLE PROJECTS:\n" + "\n".join(lines)

    # --- 5. PROJECT RULES ---
    rules = [
        "- The user's current project is marked (CURRENT). Use it by default unless they specify otherwise.",
        "- When the user mentions a project by name, match it to the list above and use that project_id.",
        "- If the user asks to compare across projects, query each relevant project separately.",
        "- If the user's project reference is ambiguous, list the matching projects and ask for clarification.",
        "- You can answer questions like \"which projects do I have access to?\" using the list above directly.",
        "- NEVER invent or add projects not in the list above. Only show projects that appear in this exact list.",
    ]
    if current_project and current_project.get("timezone"):
        rules.append(
            f"- When displaying dates/times for the current project, use timezone: {current_project['timezone']}."
        )
    if current_project and current_project.get("currency"):
        rules.append(
            f"- When displaying monetary values for the current project, use currency: {current_project['currency']}."
        )
    rules_section = "\n\nPROJECT RULES:\n" + "\n".join(rules)

    return (
        base_prompt
        + current_section
        + portfolio_section
        + modules_section
        + project_list_section
        + rules_section
    )
