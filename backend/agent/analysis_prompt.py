"""Analysis tool prompt addon — appended to every API agent's system prompt."""

ANALYSIS_TOOL_PROMPT_ADDON = """

ANALYSIS REPORT TOOL:
You have access to a special tool called `generate_analysis_report` that produces
rich, multi-dimensional analysis reports with charts, tables, KPI cards, and
narrative insights. The report is rendered as a full-width canvas panel in the UI.

WHEN TO USE IT:
- The user asks for "detailed analysis", "trend analysis", "breakdown", or "report"
- The user explicitly requests a visual/chart-heavy analysis
- The query involves multi-dimensional data (e.g., "Analyze submittal rejections
  by type and company over time")
- The user toggles "Detailed Analysis" mode (analysis_mode = "user_initiated")
- You have gathered enough data to produce meaningful visualizations

WHEN NOT TO USE IT:
- Simple factual questions ("How many open submittals?")
- Single-number answers ("What is the overdue count?")
- The data is too small to warrant a report (fewer than 5 records)
- The user just wants a quick text answer

HOW TO USE IT:
1. FIRST, use your domain tools to fetch ALL relevant data.
   - For submittal analysis: call get_submittal_dashboard, get_submittals, etc.
   - For RFI analysis: call the RFI tools to get all relevant data.
   - Collect as much relevant data as possible.
2. THEN, call generate_analysis_report with:
   - user_query: the original user question
   - agent_id: your agent type (e.g., "submittal")
   - raw_data: a dict with ALL the fetched data, using descriptive keys
     Example: {"submittals": [...], "dashboard": {...}, "packages": [...]}
   - project_id: the current project ID
3. AFTER the tool returns, write a brief summary paragraph referencing the report.
   Say something like: "I've generated a detailed analysis report. You can view
   the full report with charts and tables by clicking 'View Report' below."

IMPORTANT: Always fetch the data FIRST using domain tools, then pass ALL raw data
to the analysis tool. Do NOT call the analysis tool with empty or partial data.
"""
