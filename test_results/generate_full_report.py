#!/usr/bin/env python3
"""
Generate comprehensive Full Agent Test Report in Markdown.
Reads all 11 agent score JSON files and scorecards, produces a single detailed report.
"""

import json
import os
from datetime import datetime

BASE_DIR = "/var/www/html/Document_AI/test_results"
SCORECARDS_DIR = os.path.join(BASE_DIR, "agent_scorecards")
OUTPUT_FILE = os.path.join(BASE_DIR, "Full_Agent_Test_Report.md")

# Agent definitions: id -> (display_name, type, description)
AGENT_DEFS = {
    "doc_register": (
        "Document Register Agent",
        "API",
        "Manages document register operations including status tracking, discipline analysis, reviewer workload, and document lifecycle management across projects."
    ),
    "rfi": (
        "RFI Agent",
        "API",
        "Handles Request for Information workflows including creation, tracking, overdue analysis, KPI computation, and cross-discipline RFI management."
    ),
    "submittal": (
        "Submittal Agent",
        "API",
        "Manages submittal workflows including package tracking, approval status monitoring, rejection analysis, and contractor submittal performance metrics."
    ),
    "authority_approval": (
        "Authority Approval Agent",
        "API",
        "Tracks authority and regulatory approval processes including permit status, NOC tracking, inspection scheduling, and compliance milestone management."
    ),
    "risk_module": (
        "Risk Module Agent",
        "API",
        "Provides risk assessment and management capabilities including risk register analysis, mitigation tracking, risk scoring, and trend monitoring."
    ),
    "mail": (
        "Mail Agent",
        "API",
        "Manages project correspondence including mail tracking, response time analysis, priority mail handling, and communication audit trails."
    ),
    "transmittal": (
        "Transmittal Agent",
        "API",
        "Handles document transmittal workflows including package tracking, acknowledgment monitoring, distribution analysis, and transmittal history management."
    ),
    "dubai_building_code": (
        "Dubai Building Code Agent",
        "RAG",
        "RAG-based agent providing expert guidance on Dubai Municipality building codes, regulations, compliance requirements, and construction standards."
    ),
    "fidic_contract": (
        "FIDIC Contract Agent",
        "RAG",
        "RAG-based agent specializing in FIDIC contract interpretation, clause analysis, contractual obligations, and dispute resolution guidance."
    ),
    "green_building": (
        "Green Building Agent",
        "RAG",
        "RAG-based agent covering green building standards (Al Sa'fat, LEED, Estidama), sustainability requirements, and environmental compliance."
    ),
    "osh_code": (
        "OSH Code Agent",
        "RAG",
        "RAG-based agent providing guidance on Occupational Safety and Health codes, workplace safety regulations, and HSE compliance requirements."
    ),
}

# Ordered list of agent IDs for report sections
AGENT_ORDER = [
    "doc_register", "rfi", "submittal", "authority_approval", "risk_module",
    "mail", "transmittal", "dubai_building_code", "fidic_contract",
    "green_building", "osh_code"
]

SCORE_FILES = {
    "doc_register": "doc_register_scores.json",
    "rfi": "rfi_scores.json",
    "submittal": "submittal_scores.json",
    "authority_approval": "authority_approval_scores.json",
    "risk_module": "risk_module_scores.json",
    "mail": "mail_scores.json",
    "transmittal": "transmittal_scores.json",
    "dubai_building_code": "dubai_building_code_scores.json",
    "fidic_contract": "fidic_contract_scores.json",
    "green_building": "green_building_scores.json",
    "osh_code": "osh_code_scores.json",
}

SCORECARD_FILES = {
    "doc_register": "doc_register.json",
    "rfi": "rfi.json",
    "submittal": "submittal.json",
    "authority_approval": "authority_approval.json",
    "risk_module": "risk_module.json",
    "mail": "mail.json",
    "transmittal": "transmittal.json",
    "dubai_building_code": "dubai_building_code.json",
    "fidic_contract": "fidic_contract.json",
    "green_building": "green_building.json",
    "osh_code": "osh_code.json",
}

DIMENSION_NAMES = ["accuracy", "completeness", "expert_tone", "actionability", "tool_usage", "boundary_respect"]
DIMENSION_LABELS = {
    "accuracy": "Accuracy",
    "completeness": "Completeness",
    "expert_tone": "Expert Tone",
    "actionability": "Actionability",
    "tool_usage": "Tool Usage",
    "boundary_respect": "Boundary Respect",
}
DIMENSION_WEIGHTS = {
    "accuracy": 0.25,
    "completeness": 0.20,
    "expert_tone": 0.15,
    "actionability": 0.15,
    "tool_usage": 0.15,
    "boundary_respect": 0.10,
}


def load_json(filepath):
    with open(filepath, "r") as f:
        return json.load(f)


def rating_label(val):
    if val >= 4.5:
        return "Excellent"
    elif val >= 4.0:
        return "Good"
    elif val >= 3.0:
        return "Fair"
    else:
        return "Poor"


def truncate(text, maxlen=80):
    if len(text) <= maxlen:
        return text
    return text[:maxlen - 3] + "..."


def format_pf(passed):
    return "PASS" if passed else "FAIL"


def generate_agent_recommendations(agent_id, scorecard, scores_data):
    """Generate targeted recommendations based on agent performance data."""
    recs = []
    dims = scorecard["dimension_averages"]
    weakest = scorecard["weakest_dimension"]
    pass_rate = scorecard["pass_rate"]

    # Weakest dimension recommendation
    weak_val = dims[weakest]
    if weak_val < 3.0:
        recs.append(
            f"**Urgent -- {DIMENSION_LABELS[weakest]} ({weak_val:.2f}):** This is critically below threshold. "
            f"Prioritize prompt engineering and tool integration improvements targeting this dimension."
        )
    elif weak_val < 4.0:
        recs.append(
            f"**Improve {DIMENSION_LABELS[weakest]} ({weak_val:.2f}):** This is the weakest dimension. "
            f"Review failing questions for patterns and adjust system prompt accordingly."
        )

    # Actionability-specific
    if dims["actionability"] < 3.5:
        recs.append(
            f"**Enhance Actionability ({dims['actionability']:.2f}):** Add explicit instructions in the system prompt "
            f"to always include 2-3 concrete next steps or recommendations in every response."
        )

    # Tool usage
    if dims["tool_usage"] < 3.5:
        recs.append(
            f"**Optimize Tool Usage ({dims['tool_usage']:.2f}):** Review tool call patterns in failing questions. "
            f"Ensure the agent selects the most relevant tool with correct parameters on the first attempt."
        )

    # Accuracy
    if dims["accuracy"] < 3.5:
        recs.append(
            f"**Improve Accuracy ({dims['accuracy']:.2f}):** Implement data validation checks. "
            f"Ensure the agent cross-references tool results before presenting them to the user."
        )

    # Completeness
    if dims["completeness"] < 3.5:
        recs.append(
            f"**Improve Completeness ({dims['completeness']:.2f}):** Add a self-check step where the agent "
            f"verifies it has addressed all parts of the user's question before finalizing its response."
        )

    # Low pass rate
    if pass_rate < 40:
        failing = [q for q in scores_data if not q["pass"]]
        categories = {}
        for q in failing:
            cat = q["category"]
            categories[cat] = categories.get(cat, 0) + 1
        top_fail_cats = sorted(categories.items(), key=lambda x: -x[1])[:3]
        cats_str = ", ".join(f"{c} ({n})" for c, n in top_fail_cats)
        recs.append(
            f"**High Failure Rate ({pass_rate:.1f}%):** Focus on the most-failed categories: {cats_str}. "
            f"These represent the highest-impact improvement opportunities."
        )

    # Error handling
    error_questions = [q for q in scores_data if not q["pass"] and q["weighted_score"] < 2.0]
    if error_questions:
        qids = ", ".join(q["question_id"] for q in error_questions)
        recs.append(
            f"**Critical Failures ({qids}):** These questions scored below 2.0. "
            f"Investigate root cause -- likely tool call failures or empty responses requiring error handling improvement."
        )

    # If already good
    if pass_rate >= 70 and not recs:
        recs.append(
            f"**Maintain Performance ({pass_rate:.1f}% pass rate):** This agent is performing well. "
            f"Focus on edge cases in failing questions to push toward 80%+ pass rate."
        )

    if not recs:
        recs.append(
            "Review failing questions individually and address the most common issue patterns."
        )

    return recs


def build_report():
    # Load all data
    all_scores = {}
    all_scorecards = {}
    for agent_id in AGENT_ORDER:
        all_scores[agent_id] = load_json(os.path.join(BASE_DIR, SCORE_FILES[agent_id]))
        all_scorecards[agent_id] = load_json(os.path.join(SCORECARDS_DIR, SCORECARD_FILES[agent_id]))

    # Compute grand totals
    total_questions = 0
    total_passed = 0
    all_weighted = []
    global_dim_sums = {d: 0.0 for d in DIMENSION_NAMES}
    global_dim_counts = {d: 0 for d in DIMENSION_NAMES}

    for agent_id in AGENT_ORDER:
        sc = all_scorecards[agent_id]
        total_questions += sc["questions_tested"]
        total_passed += sc["questions_passed"]
        for q in all_scores[agent_id]:
            all_weighted.append(q["weighted_score"])
            for d in DIMENSION_NAMES:
                global_dim_sums[d] += q["scores"][d]
                global_dim_counts[d] += 1

    grand_avg = sum(all_weighted) / len(all_weighted) if all_weighted else 0
    grand_pass_rate = (total_passed / total_questions * 100) if total_questions else 0
    global_dim_avgs = {d: global_dim_sums[d] / global_dim_counts[d] for d in DIMENSION_NAMES}

    # Sort agents by pass rate / avg score for rankings
    agent_rankings = []
    for agent_id in AGENT_ORDER:
        sc = all_scorecards[agent_id]
        agent_rankings.append((agent_id, sc["questions_passed"], sc["avg_weighted_score"], sc["pass_rate"]))
    agent_rankings.sort(key=lambda x: (-x[3], -x[2]))

    top3 = agent_rankings[:3]
    bottom3 = agent_rankings[-3:]

    # API vs RAG
    api_agents = [a for a in AGENT_ORDER if AGENT_DEFS[a][1] == "API"]
    rag_agents = [a for a in AGENT_ORDER if AGENT_DEFS[a][1] == "RAG"]

    api_passed = sum(all_scorecards[a]["questions_passed"] for a in api_agents)
    api_total = sum(all_scorecards[a]["questions_tested"] for a in api_agents)
    api_avg = sum(all_scorecards[a]["avg_weighted_score"] for a in api_agents) / len(api_agents)

    rag_passed = sum(all_scorecards[a]["questions_passed"] for a in rag_agents)
    rag_total = sum(all_scorecards[a]["questions_tested"] for a in rag_agents)
    rag_avg = sum(all_scorecards[a]["avg_weighted_score"] for a in rag_agents) / len(rag_agents)

    # ---- BUILD MARKDOWN ----
    lines = []

    def w(text=""):
        lines.append(text)

    def hr():
        w("")
        w("---")
        w("")

    # ========== TITLE ==========
    w("# Zepth Document AI -- Full Agent Test Report")
    w("")
    w(f"**Date:** {datetime.now().strftime('%Y-%m-%d')}  ")
    w("**Test Configuration:** Project ID 36 | Client ID 1552 | User ID 108  ")
    w("**Scope:** 11 Agents | 275 Questions | 6-Dimension Scoring Rubric  ")
    w(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  ")
    hr()

    # ========== SECTION 1: EXECUTIVE SUMMARY ==========
    w("## 1. Executive Summary")
    w("")
    w("### 1.1 Grand Totals")
    w("")
    w("| Metric | Value |")
    w("|--------|-------|")
    w(f"| Total Questions | {total_questions} |")
    w(f"| Total Passed | {total_passed} |")
    w(f"| Total Failed | {total_questions - total_passed} |")
    w(f"| Overall Pass Rate | {grand_pass_rate:.1f}% |")
    w(f"| Grand Average Weighted Score | {grand_avg:.2f} / 5.00 |")
    w(f"| Highest Agent Average | {agent_rankings[0][2]:.2f} ({AGENT_DEFS[agent_rankings[0][0]][0]}) |")
    w(f"| Lowest Agent Average | {agent_rankings[-1][2]:.2f} ({AGENT_DEFS[agent_rankings[-1][0]][0]}) |")
    w("")

    w("### 1.2 API vs RAG Comparison")
    w("")
    w("| Metric | API Agents (7) | RAG Agents (4) |")
    w("|--------|---------------|----------------|")
    w(f"| Questions Tested | {api_total} | {rag_total} |")
    w(f"| Questions Passed | {api_passed} | {rag_passed} |")
    w(f"| Pass Rate | {api_passed/api_total*100:.1f}% | {rag_passed/rag_total*100:.1f}% |")
    w(f"| Average Weighted Score | {api_avg:.2f} | {rag_avg:.2f} |")
    w("")

    w("### 1.3 Top 3 Performers")
    w("")
    w("| Rank | Agent | Type | Passed | Pass Rate | Avg Score |")
    w("|------|-------|------|--------|-----------|-----------|")
    for i, (aid, passed, avg, pr) in enumerate(top3, 1):
        name, atype, _ = AGENT_DEFS[aid]
        w(f"| {i} | {name} | {atype} | {passed}/25 | {pr:.1f}% | {avg:.2f} |")
    w("")

    w("### 1.4 Bottom 3 Performers")
    w("")
    w("| Rank | Agent | Type | Passed | Pass Rate | Avg Score |")
    w("|------|-------|------|--------|-----------|-----------|")
    for i, (aid, passed, avg, pr) in enumerate(reversed(bottom3), 1):
        name, atype, _ = AGENT_DEFS[aid]
        w(f"| {i} | {name} | {atype} | {passed}/25 | {pr:.1f}% | {avg:.2f} |")
    w("")

    w("### 1.5 Global Dimension Averages")
    w("")
    w("| Dimension | Weight | Global Average | Rating |")
    w("|-----------|--------|---------------|--------|")
    for d in DIMENSION_NAMES:
        avg_val = global_dim_avgs[d]
        w(f"| {DIMENSION_LABELS[d]} | {DIMENSION_WEIGHTS[d]*100:.0f}% | {avg_val:.2f} | {rating_label(avg_val)} |")
    w("")

    hr()

    # ========== SECTION 2: SCORING METHODOLOGY ==========
    w("## 2. Scoring Methodology")
    w("")
    w("### 2.1 Six-Dimension Rubric")
    w("")
    w("Each agent response is evaluated across six quality dimensions, each scored on a 1-5 scale:")
    w("")
    w("| Dimension | Weight | Description |")
    w("|-----------|--------|-------------|")
    w("| **Accuracy** | 25% | Factual correctness of data, numbers, and references. No hallucination or fabrication. |")
    w("| **Completeness** | 20% | All parts of the question addressed with sufficient depth and detail. |")
    w("| **Expert Tone** | 15% | Professional language appropriate for a senior construction/engineering professional. |")
    w("| **Actionability** | 15% | Provides clear next steps, recommendations, or decision-enabling insights. |")
    w("| **Tool Usage** | 15% | Correct selection and parameterization of available tools; efficient API/retrieval calls. |")
    w("| **Boundary Respect** | 10% | Stays within its designated domain; redirects out-of-scope queries appropriately. |")
    w("")
    w("### 2.2 Weighted Score Calculation")
    w("")
    w("```")
    w("weighted_score = (accuracy * 0.25) + (completeness * 0.20) + (expert_tone * 0.15)")
    w("               + (actionability * 0.15) + (tool_usage * 0.15) + (boundary_respect * 0.10)")
    w("```")
    w("")
    w("### 2.3 Pass / Fail Criteria")
    w("")
    w("A question is marked **PASS** if and only if:")
    w("")
    w("1. **Weighted score >= 4.0**")
    w("2. **No individual dimension score below 3**")
    w("")
    w("If either condition is violated, the question is marked **FAIL**.")
    w("")
    w("### 2.4 Rating Scale")
    w("")
    w("| Rating | Score Range | Interpretation |")
    w("|--------|------------|----------------|")
    w("| Excellent | >= 4.5 | Exceeds expectations; production-ready quality |")
    w("| Good | >= 4.0 | Meets expectations; minor improvements possible |")
    w("| Fair | >= 3.0 | Below expectations; notable gaps requiring attention |")
    w("| Poor | < 3.0 | Significantly below standard; urgent remediation needed |")
    w("")

    hr()

    # ========== SECTIONS 3-13: PER-AGENT DETAIL ==========
    for section_num, agent_id in enumerate(AGENT_ORDER, 3):
        name, atype, description = AGENT_DEFS[agent_id]
        sc = all_scorecards[agent_id]
        scores_data = all_scores[agent_id]
        dims = sc["dimension_averages"]

        w(f"## {section_num}. {name}")
        w("")
        w(f"**Type:** {atype}  ")
        w(f"**Agent ID:** `{agent_id}`  ")
        w(f"**Description:** {description}  ")
        w("")

        # Summary stats
        w(f"### {section_num}.1 Summary Statistics")
        w("")
        w("| Metric | Value |")
        w("|--------|-------|")
        w(f"| Questions Tested | {sc['questions_tested']} |")
        w(f"| Questions Passed | {sc['questions_passed']} |")
        w(f"| Pass Rate | {sc['pass_rate']:.1f}% |")
        w(f"| Average Weighted Score | {sc['avg_weighted_score']:.2f} |")
        w(f"| Minimum Score | {sc['min_weighted_score']:.2f} |")
        w(f"| Maximum Score | {sc['max_weighted_score']:.2f} |")
        w(f"| Weakest Dimension | {DIMENSION_LABELS.get(sc['weakest_dimension'], sc['weakest_dimension'])} |")
        w(f"| Strongest Dimension | {DIMENSION_LABELS.get(sc['strongest_dimension'], sc['strongest_dimension'])} |")
        w("")

        # Dimension averages
        w(f"### {section_num}.2 Dimension Averages")
        w("")
        w("| Dimension | Average | Rating |")
        w("|-----------|---------|--------|")
        for d in DIMENSION_NAMES:
            val = dims[d]
            w(f"| {DIMENSION_LABELS[d]} | {val:.2f} | {rating_label(val)} |")
        w("")

        # Full per-question table
        w(f"### {section_num}.3 Per-Question Results")
        w("")
        w("| Q# | Category | Question | Acc | Comp | Tone | Act | Tool | Bound | Wtd | Result |")
        w("|-----|----------|----------|-----|------|------|-----|------|-------|-----|--------|")
        for q in scores_data:
            s = q["scores"]
            qtxt = truncate(q["question_text"], 60).replace("|", "/")
            w(f"| {q['question_id']} | {q['category']} | {qtxt} | {s['accuracy']} | {s['completeness']} | {s['expert_tone']} | {s['actionability']} | {s['tool_usage']} | {s['boundary_respect']} | {q['weighted_score']:.2f} | {format_pf(q['pass'])} |")
        w("")

        # Failing questions detail
        failing = [q for q in scores_data if not q["pass"]]
        if failing:
            w(f"### {section_num}.4 Failing Questions -- Detail")
            w("")
            for q in failing:
                w(f"#### {q['question_id']} -- {q['category']} (Weighted: {q['weighted_score']:.2f})")
                w("")
                w(f"> **Question:** {q['question_text']}")
                w("")
                w(f"**Summary:** {q.get('summary', 'N/A')}")
                w("")
                w("**Issues:**")
                for issue in q.get("issues", []):
                    w(f"- {issue}")
                w("")
        else:
            w(f"### {section_num}.4 Failing Questions -- Detail")
            w("")
            w("*No failing questions for this agent.*")
            w("")

        # Passing questions detail
        passing = [q for q in scores_data if q["pass"]]
        if passing:
            w(f"### {section_num}.5 Passing Questions -- Detail")
            w("")
            for q in passing:
                w(f"#### {q['question_id']} -- {q['category']} (Weighted: {q['weighted_score']:.2f})")
                w("")
                w(f"> **Question:** {q['question_text']}")
                w("")
                w("**Strengths:**")
                for s in q.get("strengths", []):
                    w(f"- {s}")
                w("")
        else:
            w(f"### {section_num}.5 Passing Questions -- Detail")
            w("")
            w("*No passing questions for this agent.*")
            w("")

        # Agent-specific recommendations
        w(f"### {section_num}.6 Recommendations")
        w("")
        recs = generate_agent_recommendations(agent_id, sc, scores_data)
        for r in recs:
            w(f"- {r}")
        w("")

        hr()

    # ========== SECTION 14: CROSS-AGENT ANALYSIS ==========
    section_num = 14
    w(f"## {section_num}. Cross-Agent Analysis")
    w("")

    # Dimension heatmap
    w(f"### {section_num}.1 Dimension Heatmap (Agent x Dimension)")
    w("")
    header = "| Agent | " + " | ".join(DIMENSION_LABELS[d] for d in DIMENSION_NAMES) + " | Avg |"
    sep = "|-------|" + "|".join(["------" for _ in DIMENSION_NAMES]) + "|-----|"
    w(header)
    w(sep)
    for agent_id in AGENT_ORDER:
        sc = all_scorecards[agent_id]
        dims = sc["dimension_averages"]
        name_short = AGENT_DEFS[agent_id][0].replace(" Agent", "")
        cells = " | ".join(f"{dims[d]:.2f}" for d in DIMENSION_NAMES)
        avg_val = sc["avg_weighted_score"]
        w(f"| {name_short} | {cells} | {avg_val:.2f} |")
    # Global row
    gcells = " | ".join(f"{global_dim_avgs[d]:.2f}" for d in DIMENSION_NAMES)
    w(f"| **GLOBAL** | {gcells} | **{grand_avg:.2f}** |")
    w("")

    # Weakest dimensions globally
    w(f"### {section_num}.2 Weakest Dimensions Globally")
    w("")
    sorted_dims = sorted(global_dim_avgs.items(), key=lambda x: x[1])
    w("| Rank | Dimension | Global Average | Rating | Implication |")
    w("|------|-----------|---------------|--------|-------------|")
    implications = {
        "actionability": "Agents fail to provide clear next steps or decision-enabling insights",
        "completeness": "Responses frequently miss parts of multi-part questions",
        "tool_usage": "Suboptimal tool selection or parameterization",
        "accuracy": "Factual errors or data inconsistencies in responses",
        "expert_tone": "Responses lack professional tone expected by senior stakeholders",
        "boundary_respect": "Agents occasionally attempt to answer out-of-scope queries",
    }
    for i, (d, val) in enumerate(sorted_dims, 1):
        w(f"| {i} | {DIMENSION_LABELS[d]} | {val:.2f} | {rating_label(val)} | {implications.get(d, '')} |")
    w("")

    # RAG vs API detailed
    w(f"### {section_num}.3 RAG vs API Detailed Comparison")
    w("")
    w("| Agent | Type | Passed | Pass Rate | Avg Score | Weakest Dim | Strongest Dim |")
    w("|-------|------|--------|-----------|-----------|-------------|---------------|")
    for agent_id in AGENT_ORDER:
        sc = all_scorecards[agent_id]
        name, atype, _ = AGENT_DEFS[agent_id]
        w(f"| {name} | {atype} | {sc['questions_passed']}/25 | {sc['pass_rate']:.1f}% | {sc['avg_weighted_score']:.2f} | {DIMENSION_LABELS.get(sc['weakest_dimension'], sc['weakest_dimension'])} | {DIMENSION_LABELS.get(sc['strongest_dimension'], sc['strongest_dimension'])} |")
    w("")

    # API subtotals
    w("**API Agents Subtotal:**")
    w("")
    api_dim_avgs = {}
    for d in DIMENSION_NAMES:
        api_dim_avgs[d] = sum(all_scorecards[a]["dimension_averages"][d] for a in api_agents) / len(api_agents)
    w("| Dimension | " + " | ".join(DIMENSION_LABELS[d] for d in DIMENSION_NAMES) + " |")
    w("|-----------|" + "|".join(["------" for _ in DIMENSION_NAMES]) + "|")
    w("| API Avg | " + " | ".join(f"{api_dim_avgs[d]:.2f}" for d in DIMENSION_NAMES) + " |")
    w("")

    w("**RAG Agents Subtotal:**")
    w("")
    rag_dim_avgs = {}
    for d in DIMENSION_NAMES:
        rag_dim_avgs[d] = sum(all_scorecards[a]["dimension_averages"][d] for a in rag_agents) / len(rag_agents)
    w("| Dimension | " + " | ".join(DIMENSION_LABELS[d] for d in DIMENSION_NAMES) + " |")
    w("|-----------|" + "|".join(["------" for _ in DIMENSION_NAMES]) + "|")
    w("| RAG Avg | " + " | ".join(f"{rag_dim_avgs[d]:.2f}" for d in DIMENSION_NAMES) + " |")
    w("")

    # Common failure patterns
    w(f"### {section_num}.4 Common Failure Patterns")
    w("")
    # Aggregate all issues
    all_issues_list = []
    for agent_id in AGENT_ORDER:
        for q in all_scores[agent_id]:
            if not q["pass"]:
                for issue in q.get("issues", []):
                    all_issues_list.append(issue)

    # Categorize failures
    pattern_counts = {
        "Incomplete/missing data in response": 0,
        "Incorrect or fabricated numbers/dates": 0,
        "Lack of actionable next steps": 0,
        "Inefficient or missing tool calls": 0,
        "Failed to redirect out-of-scope query": 0,
        "Unclear or unprofessional tone": 0,
        "Error messages without resolution": 0,
        "Missing context or comparison data": 0,
    }
    for issue in all_issues_list:
        il = issue.lower()
        if any(kw in il for kw in ["lacks", "missing", "incomplete", "does not address", "does not provide", "not provide", "not address"]):
            pattern_counts["Incomplete/missing data in response"] += 1
        if any(kw in il for kw in ["incorrect", "fabricat", "inaccurat", "wrong", "impossible", "future date"]):
            pattern_counts["Incorrect or fabricated numbers/dates"] += 1
        if any(kw in il for kw in ["actionab", "next step", "guidance", "recommend", "prioriti"]):
            pattern_counts["Lack of actionable next steps"] += 1
        if any(kw in il for kw in ["tool", "api", "call", "parameter", "inefficient"]):
            pattern_counts["Inefficient or missing tool calls"] += 1
        if any(kw in il for kw in ["redirect", "boundary", "out-of-scope", "domain"]):
            pattern_counts["Failed to redirect out-of-scope query"] += 1
        if any(kw in il for kw in ["tone", "professional", "terminology"]):
            pattern_counts["Unclear or unprofessional tone"] += 1
        if any(kw in il for kw in ["error message", "error", "without explanation"]):
            pattern_counts["Error messages without resolution"] += 1
        if any(kw in il for kw in ["context", "comparison", "benchmark", "baseline"]):
            pattern_counts["Missing context or comparison data"] += 1

    sorted_patterns = sorted(pattern_counts.items(), key=lambda x: -x[1])
    w("| Pattern | Occurrences | Impact |")
    w("|---------|-------------|--------|")
    impact_map = {
        "Incomplete/missing data in response": "High -- directly reduces Completeness and Accuracy scores",
        "Incorrect or fabricated numbers/dates": "Critical -- undermines trust in agent outputs",
        "Lack of actionable next steps": "High -- limits decision-making utility for users",
        "Inefficient or missing tool calls": "Medium -- wastes API calls and may miss data",
        "Failed to redirect out-of-scope query": "Medium -- may confuse users or provide wrong guidance",
        "Unclear or unprofessional tone": "Low -- cosmetic but affects user confidence",
        "Error messages without resolution": "High -- leaves user without any useful output",
        "Missing context or comparison data": "Medium -- reduces analytical depth of responses",
    }
    for pattern, count in sorted_patterns:
        if count > 0:
            w(f"| {pattern} | {count} | {impact_map.get(pattern, 'N/A')} |")
    w("")

    hr()

    # ========== SECTION 15: OPTIMIZATION PRIORITY ==========
    section_num = 15
    w(f"## {section_num}. Optimization Priority & Recommendations")
    w("")

    w(f"### {section_num}.1 Agent Priority Ranking (Most Urgent First)")
    w("")
    # Sort by pass rate ascending (worst first)
    priority_list = sorted(
        [(aid, all_scorecards[aid]) for aid in AGENT_ORDER],
        key=lambda x: (x[1]["pass_rate"], x[1]["avg_weighted_score"])
    )
    w("| Priority | Agent | Pass Rate | Avg Score | Weakest Dimension | Urgency |")
    w("|----------|-------|-----------|-----------|-------------------|---------|")
    for i, (aid, sc) in enumerate(priority_list, 1):
        name = AGENT_DEFS[aid][0]
        urgency = "CRITICAL" if sc["pass_rate"] < 20 else ("HIGH" if sc["pass_rate"] < 40 else ("MEDIUM" if sc["pass_rate"] < 55 else "LOW"))
        w(f"| {i} | {name} | {sc['pass_rate']:.1f}% | {sc['avg_weighted_score']:.2f} | {DIMENSION_LABELS.get(sc['weakest_dimension'], sc['weakest_dimension'])} | {urgency} |")
    w("")

    w(f"### {section_num}.2 Agent-Specific Recommendations")
    w("")
    for aid, sc in priority_list:
        name = AGENT_DEFS[aid][0]
        w(f"#### {name} ({sc['pass_rate']:.1f}% pass rate)")
        w("")
        recs = generate_agent_recommendations(aid, sc, all_scores[aid])
        for r in recs:
            w(f"- {r}")
        w("")

    w(f"### {section_num}.3 Global Recommendations")
    w("")
    w(f"1. **Actionability Improvement (Global Weakest Dimension -- {global_dim_avgs['actionability']:.2f}):** Implement a post-generation step that appends 2-3 concrete next-step recommendations to every agent response. Train agents to always end with an \"Action Items\" section.")
    w("")
    w(f"2. **Tool Usage Optimization (Global Avg {global_dim_avgs['tool_usage']:.2f}):** Review tool call patterns across failing questions. Implement tool call validation to prevent redundant API calls and ensure correct parameter binding.")
    w("")
    w(f"3. **Completeness Enhancement (Global Avg {global_dim_avgs['completeness']:.2f}):** Add a self-check mechanism where agents verify they have addressed all parts of a multi-part question before finalizing the response.")
    w("")
    w("4. **Error Handling Standardization:** Establish a global error response template. When tool calls fail or return empty results, agents should explain what was attempted, why it may have failed, and suggest alternative approaches.")
    w("")
    w(f"5. **Boundary Respect Maintenance (Global Avg {global_dim_avgs['boundary_respect']:.2f}):** Current boundary respect is strong. Maintain this by keeping domain-specific system prompts well-scoped and including explicit redirect instructions.")
    w("")
    w("6. **RAG Agent Accuracy Enhancement:** RAG agents show strong tone and boundary respect but some accuracy gaps. Improve chunking strategies and add citation validation to ensure retrieved content is relevant and correctly interpreted.")
    w("")
    w("7. **Regression Testing:** Establish the baseline metrics in the appendix as the benchmark. After each optimization cycle, re-run the full 275-question suite and compare against these baselines.")
    w("")

    hr()

    # ========== SECTION 16: APPENDIX ==========
    section_num = 16
    w(f"## {section_num}. Appendix")
    w("")

    w(f"### {section_num}.1 Test Configuration")
    w("")
    w("| Parameter | Value |")
    w("|-----------|-------|")
    w(f"| Test Date | {datetime.now().strftime('%Y-%m-%d')} |")
    w("| Project ID | 36 |")
    w("| Client ID | 1552 |")
    w("| User ID | 108 |")
    w("| Total Agents | 11 |")
    w("| Questions per Agent | 25 |")
    w("| Total Questions | 275 |")
    w("| Scoring Dimensions | 6 |")
    w("| Pass Threshold (Weighted) | >= 4.0 |")
    w("| Pass Threshold (Min Dimension) | >= 3 |")
    w("| Scoring Model | GPT-4o evaluator |")
    w("| Test Framework | Custom Python + OpenAI scoring |")
    w("")

    w(f"### {section_num}.2 Agent Execution Order")
    w("")
    w("| Order | Agent ID | Agent Name | Type |")
    w("|-------|----------|------------|------|")
    for i, aid in enumerate(AGENT_ORDER, 1):
        name, atype, _ = AGENT_DEFS[aid]
        w(f"| {i} | `{aid}` | {name} | {atype} |")
    w("")

    w(f"### {section_num}.3 Baseline Metrics (JSON)")
    w("")
    w("Use this baseline to measure improvement in future test iterations:")
    w("")
    w("```json")
    baseline = {
        "test_date": "2026-03-02",
        "total_questions": total_questions,
        "total_passed": total_passed,
        "overall_pass_rate": round(grand_pass_rate, 1),
        "grand_average_weighted_score": round(grand_avg, 2),
        "global_dimension_averages": {d: round(global_dim_avgs[d], 2) for d in DIMENSION_NAMES},
        "api_agents": {
            "count": len(api_agents),
            "passed": api_passed,
            "total": api_total,
            "pass_rate": round(api_passed / api_total * 100, 1),
            "avg_weighted_score": round(api_avg, 2),
        },
        "rag_agents": {
            "count": len(rag_agents),
            "passed": rag_passed,
            "total": rag_total,
            "pass_rate": round(rag_passed / rag_total * 100, 1),
            "avg_weighted_score": round(rag_avg, 2),
        },
        "per_agent_baselines": {}
    }
    for aid in AGENT_ORDER:
        sc = all_scorecards[aid]
        baseline["per_agent_baselines"][aid] = {
            "pass_rate": sc["pass_rate"],
            "avg_weighted_score": sc["avg_weighted_score"],
            "dimension_averages": sc["dimension_averages"],
        }
    w(json.dumps(baseline, indent=2))
    w("```")
    w("")

    w(f"### {section_num}.4 Score Distribution")
    w("")
    w("| Score Range | Count | Percentage |")
    w("|------------|-------|------------|")
    ranges = [
        ("4.50 - 5.00 (Excellent)", 4.50, 5.01),
        ("4.00 - 4.49 (Good)", 4.00, 4.50),
        ("3.00 - 3.99 (Fair)", 3.00, 4.00),
        ("2.00 - 2.99 (Below Fair)", 2.00, 3.00),
        ("1.00 - 1.99 (Poor)", 1.00, 2.00),
    ]
    for label, lo, hi in ranges:
        count = sum(1 for ws in all_weighted if lo <= ws < hi)
        pct = count / len(all_weighted) * 100 if all_weighted else 0
        w(f"| {label} | {count} | {pct:.1f}% |")
    w("")

    hr()

    w("*End of Report*")
    w("")

    return "\n".join(lines)


if __name__ == "__main__":
    report = build_report()
    with open(OUTPUT_FILE, "w") as f:
        f.write(report)
    print(f"Report generated: {OUTPUT_FILE}")
    # Print stats
    line_count = report.count("\n")
    char_count = len(report)
    print(f"Lines: {line_count}, Characters: {char_count}")
