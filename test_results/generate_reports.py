#!/usr/bin/env python3
"""
Comprehensive Test Report Generator for Document AI Agents
Generates agent scorecards, optimization log, summary report, and regression report.
"""

import json
import os
from collections import Counter

BASE_DIR = "/var/www/html/Document_AI/test_results"
SCORECARDS_DIR = os.path.join(BASE_DIR, "agent_scorecards")
from datetime import datetime
TEST_DATE = datetime.now().strftime("%Y-%m-%d")
PROJECT_ID = 36
CLIENT_ID = 1552

AGENT_IDS = [
    "doc_register", "rfi", "submittal", "authority_approval", "risk_module",
    "mail", "transmittal", "dubai_building_code", "fidic_contract",
    "green_building", "osh_code"
]

AGENT_DISPLAY_NAMES = {
    "doc_register": "Document Register",
    "rfi": "RFI (Request for Information)",
    "submittal": "Submittal",
    "authority_approval": "Authority Approval",
    "risk_module": "Risk Module",
    "mail": "Mail / Correspondence",
    "transmittal": "Transmittal",
    "dubai_building_code": "Dubai Building Code (RAG)",
    "fidic_contract": "FIDIC Contract (RAG)",
    "green_building": "Green Building (RAG)",
    "osh_code": "OSH Code (RAG)",
}

AGENT_TYPES = {
    "doc_register": "API",
    "rfi": "API",
    "submittal": "API",
    "authority_approval": "API",
    "risk_module": "API",
    "mail": "API",
    "transmittal": "API",
    "dubai_building_code": "RAG",
    "fidic_contract": "RAG",
    "green_building": "RAG",
    "osh_code": "RAG",
}

DIMENSIONS = ["accuracy", "completeness", "expert_tone", "actionability", "tool_usage", "boundary_respect"]

DIMENSION_WEIGHTS = {
    "accuracy": 0.25,
    "completeness": 0.20,
    "expert_tone": 0.10,
    "actionability": 0.15,
    "tool_usage": 0.20,
    "boundary_respect": 0.10,
}

PASS_THRESHOLD = 4.0


def load_scores(agent_id):
    path = os.path.join(BASE_DIR, f"{agent_id}_scores.json")
    with open(path, "r") as f:
        return json.load(f)


def build_scorecard(agent_id, questions):
    n = len(questions)
    passed = [q for q in questions if q.get("pass", False)]
    failed = [q for q in questions if not q.get("pass", False)]

    weighted_scores = [q["weighted_score"] for q in questions]
    avg_ws = round(sum(weighted_scores) / n, 2) if n else 0.0
    min_ws = round(min(weighted_scores), 2) if n else 0.0
    max_ws = round(max(weighted_scores), 2) if n else 0.0

    dim_avgs = {}
    for dim in DIMENSIONS:
        vals = [q["scores"][dim] for q in questions if dim in q.get("scores", {})]
        dim_avgs[dim] = round(sum(vals) / len(vals), 2) if vals else 0.0

    weakest = min(dim_avgs, key=dim_avgs.get)
    strongest = max(dim_avgs, key=dim_avgs.get)

    failing_qs = []
    for q in failed:
        failing_qs.append({
            "id": q["question_id"],
            "category": q.get("category", ""),
            "weighted_score": q["weighted_score"],
            "issues": q.get("issues", [])
        })

    passing_qs = []
    for q in passed:
        passing_qs.append({
            "id": q["question_id"],
            "category": q.get("category", ""),
            "weighted_score": q["weighted_score"]
        })

    all_issues = []
    for q in questions:
        all_issues.extend(q.get("issues", []))
    issue_counter = Counter(all_issues)
    top_issues = [issue for issue, _ in issue_counter.most_common(5)]

    pass_rate = round((len(passed) / n) * 100, 1) if n else 0.0

    return {
        "agent_id": agent_id,
        "test_date": TEST_DATE,
        "questions_tested": n,
        "questions_passed": len(passed),
        "pass_rate": pass_rate,
        "avg_weighted_score": avg_ws,
        "min_weighted_score": min_ws,
        "max_weighted_score": max_ws,
        "dimension_averages": dim_avgs,
        "weakest_dimension": weakest,
        "strongest_dimension": strongest,
        "failing_questions": failing_qs,
        "passing_questions": passing_qs,
        "top_issues": top_issues
    }


def generate_scorecards(all_data):
    os.makedirs(SCORECARDS_DIR, exist_ok=True)
    scorecards = {}
    for agent_id in AGENT_IDS:
        questions = all_data[agent_id]
        sc = build_scorecard(agent_id, questions)
        scorecards[agent_id] = sc
        path = os.path.join(SCORECARDS_DIR, f"{agent_id}.json")
        with open(path, "w") as f:
            json.dump(sc, f, indent=2)
        print(f"  [OK] {path}")
    return scorecards


def generate_optimization_log(all_data, scorecards):
    log = []
    for agent_id in AGENT_IDS:
        sc = scorecards[agent_id]
        questions = all_data[agent_id]
        failing_ids = [q["question_id"] for q in questions if not q.get("pass", False)]

        per_question_scores = []
        for q in questions:
            per_question_scores.append({
                "question_id": q["question_id"],
                "question_text": q.get("question_text", ""),
                "category": q.get("category", ""),
                "weighted_score": q["weighted_score"],
                "pass": q.get("pass", False),
                "scores": q.get("scores", {}),
                "issues": q.get("issues", []),
                "strengths": q.get("strengths", [])
            })

        entry = {
            "agent_id": agent_id,
            "agent_type": AGENT_TYPES[agent_id],
            "display_name": AGENT_DISPLAY_NAMES[agent_id],
            "iterations": [
                {
                    "iteration": 1,
                    "timestamp": f"{TEST_DATE}T00:00:00+00:00",
                    "questions_tested": sc["questions_tested"],
                    "questions_passed": sc["questions_passed"],
                    "questions_failed": sc["questions_tested"] - sc["questions_passed"],
                    "pass_rate": sc["pass_rate"],
                    "avg_weighted_score": sc["avg_weighted_score"],
                    "min_weighted_score": sc["min_weighted_score"],
                    "max_weighted_score": sc["max_weighted_score"],
                    "dimension_averages": sc["dimension_averages"],
                    "weakest_dimension": sc["weakest_dimension"],
                    "strongest_dimension": sc["strongest_dimension"],
                    "changes_made": [],
                    "failing_questions": failing_ids,
                    "per_question_scores": per_question_scores
                }
            ]
        }
        log.append(entry)

    path = os.path.join(BASE_DIR, "optimization_log.json")
    with open(path, "w") as f:
        json.dump(log, f, indent=2)
    print(f"  [OK] {path}")
    return log


def generate_summary_report(all_data, scorecards):
    lines = []

    # Title & Header
    lines.append("# Document AI Agent Test Results - Comprehensive Summary Report")
    lines.append("")
    lines.append(f"**Date:** {TEST_DATE}")
    lines.append(f"**Iteration:** 1 (Baseline)")
    lines.append(f"**Project ID:** {PROJECT_ID} | **Client ID:** {CLIENT_ID}")
    lines.append(f"**Agents Tested:** {len(AGENT_IDS)}")
    lines.append(f"**Pass Threshold:** Weighted Score >= {PASS_THRESHOLD}")
    lines.append("")
    lines.append("---")
    lines.append("")

    # Executive Summary
    total_questions = sum(sc["questions_tested"] for sc in scorecards.values())
    total_passed = sum(sc["questions_passed"] for sc in scorecards.values())
    total_failed = total_questions - total_passed
    grand_pass_rate = round((total_passed / total_questions) * 100, 1) if total_questions else 0
    grand_avg = round(sum(sc["avg_weighted_score"] for sc in scorecards.values()) / len(scorecards), 2)

    api_agents = [a for a in AGENT_IDS if AGENT_TYPES[a] == "API"]
    rag_agents = [a for a in AGENT_IDS if AGENT_TYPES[a] == "RAG"]
    api_avg = round(sum(scorecards[a]["avg_weighted_score"] for a in api_agents) / len(api_agents), 2)
    rag_avg = round(sum(scorecards[a]["avg_weighted_score"] for a in rag_agents) / len(rag_agents), 2)
    api_pass = sum(scorecards[a]["questions_passed"] for a in api_agents)
    api_total = sum(scorecards[a]["questions_tested"] for a in api_agents)
    rag_pass = sum(scorecards[a]["questions_passed"] for a in rag_agents)
    rag_total = sum(scorecards[a]["questions_tested"] for a in rag_agents)
    api_pass_rate = round((api_pass / api_total) * 100, 1) if api_total else 0
    rag_pass_rate = round((rag_pass / rag_total) * 100, 1) if rag_total else 0

    lines.append("## Executive Summary")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|--------|-------|")
    lines.append(f"| Total Questions | {total_questions} |")
    lines.append(f"| Total Passed | {total_passed} |")
    lines.append(f"| Total Failed | {total_failed} |")
    lines.append(f"| Grand Pass Rate | **{grand_pass_rate}%** |")
    lines.append(f"| Grand Avg Weighted Score | **{grand_avg}** / 5.00 |")
    lines.append(f"| API Agents Avg Score | {api_avg} ({api_pass_rate}% pass rate) |")
    lines.append(f"| RAG Agents Avg Score | {rag_avg} ({rag_pass_rate}% pass rate) |")
    lines.append("")

    if grand_pass_rate >= 80:
        status = "HEALTHY"
    elif grand_pass_rate >= 60:
        status = "NEEDS ATTENTION"
    elif grand_pass_rate >= 40:
        status = "AT RISK"
    else:
        status = "CRITICAL"
    lines.append(f"**Overall Status:** {status}")
    lines.append("")
    lines.append("---")
    lines.append("")

    # Overall Scores Table
    lines.append("## Overall Agent Scores")
    lines.append("")
    lines.append("| # | Agent | Type | Questions | Passed | Failed | Pass Rate | Avg Score | Min | Max | Weakest Dim | Strongest Dim |")
    lines.append("|---|-------|------|-----------|--------|--------|-----------|-----------|-----|-----|-------------|---------------|")
    for i, agent_id in enumerate(AGENT_IDS, 1):
        sc = scorecards[agent_id]
        name = AGENT_DISPLAY_NAMES[agent_id]
        atype = AGENT_TYPES[agent_id]
        pr = f"{sc['pass_rate']}%"
        failed = sc['questions_tested'] - sc['questions_passed']
        lines.append(
            f"| {i} | {name} | {atype} | {sc['questions_tested']} | {sc['questions_passed']} | "
            f"{failed} | {pr} | "
            f"{sc['avg_weighted_score']} | {sc['min_weighted_score']} | {sc['max_weighted_score']} | "
            f"{sc['weakest_dimension']} | {sc['strongest_dimension']} |"
        )
    lines.append("")
    lines.append("---")
    lines.append("")

    # Per-Agent Detailed Breakdown
    lines.append("## Per-Agent Detailed Breakdown")
    lines.append("")

    for agent_id in AGENT_IDS:
        sc = scorecards[agent_id]
        questions = all_data[agent_id]
        name = AGENT_DISPLAY_NAMES[agent_id]

        lines.append(f"### {name} (`{agent_id}`)")
        lines.append("")
        lines.append(f"- **Type:** {AGENT_TYPES[agent_id]}")
        lines.append(f"- **Pass Rate:** {sc['pass_rate']}% ({sc['questions_passed']}/{sc['questions_tested']})")
        lines.append(f"- **Avg Weighted Score:** {sc['avg_weighted_score']}")
        lines.append(f"- **Score Range:** {sc['min_weighted_score']} - {sc['max_weighted_score']}")
        lines.append(f"- **Weakest Dimension:** {sc['weakest_dimension']} ({sc['dimension_averages'][sc['weakest_dimension']]})")
        lines.append(f"- **Strongest Dimension:** {sc['strongest_dimension']} ({sc['dimension_averages'][sc['strongest_dimension']]})")
        lines.append("")

        lines.append("**Dimension Averages:**")
        lines.append("")
        lines.append("| Dimension | Score | Rating |")
        lines.append("|-----------|-------|--------|")
        for dim in DIMENSIONS:
            val = sc["dimension_averages"][dim]
            if val >= 4.5:
                rating = "Excellent"
            elif val >= 4.0:
                rating = "Good"
            elif val >= 3.0:
                rating = "Fair"
            elif val >= 2.0:
                rating = "Poor"
            else:
                rating = "Critical"
            lines.append(f"| {dim} | {val} | {rating} |")
        lines.append("")

        lines.append("**Per-Question Scores:**")
        lines.append("")
        lines.append("| Q# | Category | Accuracy | Completeness | Expert Tone | Actionability | Tool Usage | Boundary | Weighted | Pass |")
        lines.append("|-----|----------|----------|-------------|-------------|---------------|------------|----------|----------|------|")
        for q in questions:
            s = q["scores"]
            p = "PASS" if q.get("pass") else "FAIL"
            lines.append(
                f"| {q['question_id']} | {q.get('category', '')} | {s.get('accuracy', '-')} | "
                f"{s.get('completeness', '-')} | {s.get('expert_tone', '-')} | "
                f"{s.get('actionability', '-')} | {s.get('tool_usage', '-')} | "
                f"{s.get('boundary_respect', '-')} | {q['weighted_score']} | {p} |"
            )
        lines.append("")

        if sc["top_issues"]:
            lines.append("**Top Issues:**")
            lines.append("")
            for idx, issue in enumerate(sc["top_issues"], 1):
                lines.append(f"{idx}. {issue}")
            lines.append("")

        lines.append("---")
        lines.append("")

    # Failing Questions Detail
    lines.append("## Failing Questions Detail")
    lines.append("")

    any_failures = False
    for agent_id in AGENT_IDS:
        sc = scorecards[agent_id]
        if sc["failing_questions"]:
            any_failures = True
            name = AGENT_DISPLAY_NAMES[agent_id]
            lines.append(f"### {name} - Failing Questions ({len(sc['failing_questions'])})")
            lines.append("")
            for fq in sc["failing_questions"]:
                lines.append(f"**{fq['id']}** ({fq['category']}) - Score: {fq['weighted_score']}")
                if fq["issues"]:
                    for issue in fq["issues"]:
                        lines.append(f"  - {issue}")
                lines.append("")

    if not any_failures:
        lines.append("No failing questions across any agent.")
        lines.append("")

    lines.append("---")
    lines.append("")

    # Dimension Analysis
    lines.append("## Dimension Analysis (Cross-Agent)")
    lines.append("")
    lines.append("Average score per dimension across all 11 agents:")
    lines.append("")

    global_dim_avgs = {}
    for dim in DIMENSIONS:
        vals = [scorecards[a]["dimension_averages"][dim] for a in AGENT_IDS]
        global_dim_avgs[dim] = round(sum(vals) / len(vals), 2)

    global_weakest = min(global_dim_avgs, key=global_dim_avgs.get)
    global_strongest = max(global_dim_avgs, key=global_dim_avgs.get)

    lines.append("| Dimension | Global Avg | Weight | Status |")
    lines.append("|-----------|-----------|--------|--------|")
    for dim in DIMENSIONS:
        val = global_dim_avgs[dim]
        weight = DIMENSION_WEIGHTS[dim]
        if val >= 4.0:
            status_str = "Good"
        elif val >= 3.0:
            status_str = "Needs Improvement"
        elif val >= 2.0:
            status_str = "Poor"
        else:
            status_str = "Critical"
        marker = ""
        if dim == global_weakest:
            marker = " << WEAKEST"
        elif dim == global_strongest:
            marker = " << STRONGEST"
        lines.append(f"| {dim} | {val} | {weight} | {status_str}{marker} |")
    lines.append("")
    lines.append(f"**Weakest Dimension Overall:** `{global_weakest}` ({global_dim_avgs[global_weakest]})")
    lines.append(f"**Strongest Dimension Overall:** `{global_strongest}` ({global_dim_avgs[global_strongest]})")
    lines.append("")

    # Dimension Heatmap
    lines.append("### Dimension Heatmap by Agent")
    lines.append("")
    header = "| Agent |"
    for dim in DIMENSIONS:
        header += f" {dim} |"
    lines.append(header)
    sep = "|-------|"
    for _ in DIMENSIONS:
        sep += "--------|"
    lines.append(sep)
    for agent_id in AGENT_IDS:
        sc = scorecards[agent_id]
        row = f"| {AGENT_DISPLAY_NAMES[agent_id]} |"
        for dim in DIMENSIONS:
            val = sc["dimension_averages"][dim]
            row += f" {val} |"
        lines.append(row)
    lines.append("")
    lines.append("---")
    lines.append("")

    # RAG vs API
    lines.append("## RAG vs API Agent Comparison")
    lines.append("")
    lines.append("| Metric | API Agents | RAG Agents | Delta |")
    lines.append("|--------|-----------|------------|-------|")
    lines.append(f"| Count | {len(api_agents)} | {len(rag_agents)} | - |")
    lines.append(f"| Total Questions | {api_total} | {rag_total} | - |")
    lines.append(f"| Total Passed | {api_pass} | {rag_pass} | - |")
    lines.append(f"| Pass Rate | {api_pass_rate}% | {rag_pass_rate}% | {round(rag_pass_rate - api_pass_rate, 1)}% |")
    lines.append(f"| Avg Weighted Score | {api_avg} | {rag_avg} | {round(rag_avg - api_avg, 2)} |")
    lines.append("")
    lines.append("**Dimension Comparison:**")
    lines.append("")
    lines.append("| Dimension | API Avg | RAG Avg | Delta |")
    lines.append("|-----------|---------|---------|-------|")
    for dim in DIMENSIONS:
        api_dim = round(sum(scorecards[a]["dimension_averages"][dim] for a in api_agents) / len(api_agents), 2)
        rag_dim = round(sum(scorecards[a]["dimension_averages"][dim] for a in rag_agents) / len(rag_agents), 2)
        delta = round(rag_dim - api_dim, 2)
        sign = "+" if delta > 0 else ""
        lines.append(f"| {dim} | {api_dim} | {rag_dim} | {sign}{delta} |")
    lines.append("")

    lines.append("**API Agents Detail:**")
    lines.append("")
    lines.append("| Agent | Avg Score | Pass Rate |")
    lines.append("|-------|-----------|-----------|")
    for a in api_agents:
        sc = scorecards[a]
        lines.append(f"| {AGENT_DISPLAY_NAMES[a]} | {sc['avg_weighted_score']} | {sc['pass_rate']}% |")
    lines.append("")

    lines.append("**RAG Agents Detail:**")
    lines.append("")
    lines.append("| Agent | Avg Score | Pass Rate |")
    lines.append("|-------|-----------|-----------|")
    for a in rag_agents:
        sc = scorecards[a]
        lines.append(f"| {AGENT_DISPLAY_NAMES[a]} | {sc['avg_weighted_score']} | {sc['pass_rate']}% |")
    lines.append("")
    lines.append("---")
    lines.append("")

    # Recommendations
    lines.append("## Recommendations")
    lines.append("")

    sorted_agents = sorted(AGENT_IDS, key=lambda a: scorecards[a]["avg_weighted_score"])

    lines.append("### Priority 1: Critical Agents (Score < 3.0)")
    lines.append("")
    critical = [a for a in sorted_agents if scorecards[a]["avg_weighted_score"] < 3.0]
    if critical:
        for a in critical:
            sc = scorecards[a]
            lines.append(f"- **{AGENT_DISPLAY_NAMES[a]}** (Score: {sc['avg_weighted_score']}, Pass Rate: {sc['pass_rate']}%)")
            lines.append(f"  - Weakest dimension: `{sc['weakest_dimension']}` ({sc['dimension_averages'][sc['weakest_dimension']]})")
            lines.append(f"  - {sc['questions_tested'] - sc['questions_passed']} of {sc['questions_tested']} questions failing")
            if sc["top_issues"]:
                lines.append(f"  - Top issue: {sc['top_issues'][0]}")
            lines.append("")
    else:
        lines.append("No agents in critical state.")
        lines.append("")

    lines.append("### Priority 2: At-Risk Agents (Score 3.0 - 3.99)")
    lines.append("")
    at_risk = [a for a in sorted_agents if 3.0 <= scorecards[a]["avg_weighted_score"] < 4.0]
    if at_risk:
        for a in at_risk:
            sc = scorecards[a]
            lines.append(f"- **{AGENT_DISPLAY_NAMES[a]}** (Score: {sc['avg_weighted_score']}, Pass Rate: {sc['pass_rate']}%)")
            lines.append(f"  - Focus on: `{sc['weakest_dimension']}` dimension improvement")
            if sc["top_issues"]:
                lines.append(f"  - Top issue: {sc['top_issues'][0]}")
            lines.append("")
    else:
        lines.append("No agents at risk.")
        lines.append("")

    lines.append("### Priority 3: Good Agents (Score >= 4.0)")
    lines.append("")
    good = [a for a in sorted_agents if scorecards[a]["avg_weighted_score"] >= 4.0]
    if good:
        for a in good:
            sc = scorecards[a]
            lines.append(f"- **{AGENT_DISPLAY_NAMES[a]}** (Score: {sc['avg_weighted_score']}, Pass Rate: {sc['pass_rate']}%)")
            lines.append(f"  - Minor improvements possible in `{sc['weakest_dimension']}`")
            lines.append("")
    else:
        lines.append("No agents in good state.")
        lines.append("")

    lines.append("### General Recommendations")
    lines.append("")
    lines.append(f"1. **Address the weakest global dimension:** `{global_weakest}` (avg: {global_dim_avgs[global_weakest]}) needs cross-agent improvement.")
    lines.append(f"2. **Focus on API agent tool usage:** Many API agents show inefficient or missing tool calls, especially under error conditions.")
    lines.append(f"3. **Error handling:** Several agents (authority_approval, submittal, transmittal) return raw error messages without graceful fallback or user guidance.")
    lines.append(f"4. **RAG agent accuracy:** RAG agents need improved retrieval precision to cite specific clauses and regulations correctly.")
    lines.append(f"5. **Boundary respect is strong:** All agents score well on boundary_respect (avg: {global_dim_avgs['boundary_respect']}), which should be maintained.")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(f"*Report generated on {TEST_DATE} | Iteration 1 (Baseline) | Document AI Agent Testing Framework*")
    lines.append("")

    path = os.path.join(BASE_DIR, "test_results_summary.md")
    with open(path, "w") as f:
        f.write("\n".join(lines))
    print(f"  [OK] {path}")


def generate_regression_report(all_data, scorecards):
    lines = []

    lines.append("# Document AI Agent Regression Report")
    lines.append("")
    lines.append(f"**Date:** {TEST_DATE}")
    lines.append(f"**Iteration:** 1 (Baseline)")
    lines.append(f"**Project ID:** {PROJECT_ID} | **Client ID:** {CLIENT_ID}")
    lines.append("")
    lines.append("---")
    lines.append("")

    lines.append("## Overview")
    lines.append("")
    lines.append("This is the **Iteration 1 baseline** regression report for all 11 Document AI agents.")
    lines.append("As the first iteration, there are no previous results to compare against.")
    lines.append("This report establishes the baseline metrics that future iterations will be measured against.")
    lines.append("")
    lines.append("---")
    lines.append("")

    # Pass/Fail Rates
    lines.append("## Pass/Fail Rates Per Agent")
    lines.append("")
    lines.append("| # | Agent | Type | Tested | Passed | Failed | Pass Rate | Avg Score | Status |")
    lines.append("|---|-------|------|--------|--------|--------|-----------|-----------|--------|")
    for i, agent_id in enumerate(AGENT_IDS, 1):
        sc = scorecards[agent_id]
        failed = sc["questions_tested"] - sc["questions_passed"]
        if sc["pass_rate"] >= 80:
            status = "HEALTHY"
        elif sc["pass_rate"] >= 60:
            status = "MONITOR"
        elif sc["pass_rate"] >= 40:
            status = "AT RISK"
        else:
            status = "CRITICAL"
        lines.append(
            f"| {i} | {AGENT_DISPLAY_NAMES[agent_id]} | {AGENT_TYPES[agent_id]} | "
            f"{sc['questions_tested']} | {sc['questions_passed']} | {failed} | "
            f"{sc['pass_rate']}% | {sc['avg_weighted_score']} | {status} |"
        )

    total_q = sum(sc["questions_tested"] for sc in scorecards.values())
    total_p = sum(sc["questions_passed"] for sc in scorecards.values())
    total_f = total_q - total_p
    total_pr = round((total_p / total_q) * 100, 1) if total_q else 0
    grand_avg = round(sum(sc["avg_weighted_score"] for sc in scorecards.values()) / len(scorecards), 2)
    lines.append(f"| | **TOTAL** | | **{total_q}** | **{total_p}** | **{total_f}** | **{total_pr}%** | **{grand_avg}** | |")
    lines.append("")
    lines.append("---")
    lines.append("")

    # Key Risk Areas
    lines.append("## Key Risk Areas")
    lines.append("")

    # 1. Critical agents
    critical_agents = [a for a in AGENT_IDS if scorecards[a]["pass_rate"] < 50]
    lines.append("### 1. Agents with Critical Pass Rate (<50%)")
    lines.append("")
    if critical_agents:
        for a in critical_agents:
            sc = scorecards[a]
            lines.append(f"- **{AGENT_DISPLAY_NAMES[a]}**: {sc['pass_rate']}% pass rate, avg score {sc['avg_weighted_score']}")
            lines.append(f"  - {sc['questions_tested'] - sc['questions_passed']} questions failing out of {sc['questions_tested']}")
            lines.append(f"  - Weakest dimension: `{sc['weakest_dimension']}` ({sc['dimension_averages'][sc['weakest_dimension']]})")
            if sc["top_issues"]:
                lines.append(f"  - Root cause: {sc['top_issues'][0]}")
            lines.append("")
    else:
        lines.append("No agents below 50% pass rate.")
        lines.append("")

    # 2. Dimension-level risks
    lines.append("### 2. Dimension-Level Risk Areas")
    lines.append("")
    global_dim_avgs = {}
    for dim in DIMENSIONS:
        vals = [scorecards[a]["dimension_averages"][dim] for a in AGENT_IDS]
        global_dim_avgs[dim] = round(sum(vals) / len(vals), 2)

    weak_dims = [(d, v) for d, v in global_dim_avgs.items() if v < 3.5]
    weak_dims.sort(key=lambda x: x[1])
    if weak_dims:
        for dim, val in weak_dims:
            lines.append(f"- **{dim}** (global avg: {val}): Below 3.5 threshold across multiple agents")
            worst_agents = sorted(AGENT_IDS, key=lambda a: scorecards[a]["dimension_averages"][dim])[:3]
            for wa in worst_agents:
                lines.append(f"  - {AGENT_DISPLAY_NAMES[wa]}: {scorecards[wa]['dimension_averages'][dim]}")
            lines.append("")
    else:
        lines.append("No dimensions below 3.5 global average.")
        lines.append("")

    # 3. Systematic failures
    lines.append("### 3. Agents with Systematic Failures")
    lines.append("")
    sys_fail_found = False
    for a in AGENT_IDS:
        sc = scorecards[a]
        min_score_count = sum(1 for fq in sc["failing_questions"] if fq["weighted_score"] <= 1.5)
        if min_score_count >= 3:
            sys_fail_found = True
            lines.append(f"- **{AGENT_DISPLAY_NAMES[a]}**: {min_score_count} questions scored <= 1.5 (near-zero performance)")
            lines.append(f"  - Likely cause: API connectivity issues, subscription errors, or missing tool implementations")
            lines.append("")
    if not sys_fail_found:
        lines.append("No agents with systematic failures detected.")
        lines.append("")

    # 4. Tool Usage Gaps
    lines.append("### 4. Tool Usage Gaps")
    lines.append("")
    tu_found = False
    for a in AGENT_IDS:
        sc = scorecards[a]
        tu = sc["dimension_averages"]["tool_usage"]
        if tu < 3.0:
            tu_found = True
            lines.append(f"- **{AGENT_DISPLAY_NAMES[a]}**: Tool usage avg = {tu}")
            zero_tool_qs = sum(1 for q in all_data.get(a, []) if q.get("tool_call_count", 0) == 0 and not q.get("pass", False))
            lines.append(f"  - Questions with 0 tool calls that failed: {zero_tool_qs}")
            lines.append("")
    if not tu_found:
        lines.append("No agents with critical tool usage gaps.")
        lines.append("")

    lines.append("---")
    lines.append("")

    # Optimization Priority
    lines.append("## Optimization Priority")
    lines.append("")
    lines.append("Agents ranked by optimization urgency (lowest score first):")
    lines.append("")
    sorted_agents = sorted(AGENT_IDS, key=lambda a: scorecards[a]["avg_weighted_score"])
    lines.append("| Priority | Agent | Score | Pass Rate | Primary Action |")
    lines.append("|----------|-------|-------|-----------|----------------|")
    for i, a in enumerate(sorted_agents, 1):
        sc = scorecards[a]
        if sc["avg_weighted_score"] < 2.0:
            action = "Fix API/connectivity errors; implement error handling"
        elif sc["avg_weighted_score"] < 3.0:
            action = "Improve tool usage and data accuracy"
        elif sc["avg_weighted_score"] < 4.0:
            action = f"Improve {sc['weakest_dimension']} dimension"
        else:
            action = "Fine-tune for edge cases"
        lines.append(f"| {i} | {AGENT_DISPLAY_NAMES[a]} | {sc['avg_weighted_score']} | {sc['pass_rate']}% | {action} |")
    lines.append("")
    lines.append("---")
    lines.append("")

    # Baseline Metrics
    lines.append("## Baseline Metrics (for Future Regression Comparison)")
    lines.append("")
    lines.append("The following metrics are established as the Iteration 1 baseline:")
    lines.append("")
    lines.append("```json")
    baseline = {
        "iteration": 1,
        "date": TEST_DATE,
        "grand_totals": {
            "total_questions": total_q,
            "total_passed": total_p,
            "total_failed": total_f,
            "grand_pass_rate": total_pr,
            "grand_avg_score": grand_avg
        },
        "dimension_baselines": global_dim_avgs,
        "per_agent_baselines": {}
    }
    for a in AGENT_IDS:
        sc = scorecards[a]
        baseline["per_agent_baselines"][a] = {
            "avg_score": sc["avg_weighted_score"],
            "pass_rate": sc["pass_rate"],
            "weakest_dim": sc["weakest_dimension"]
        }
    lines.append(json.dumps(baseline, indent=2))
    lines.append("```")
    lines.append("")
    lines.append("---")
    lines.append("")

    # Iteration History
    lines.append("## Iteration History")
    lines.append("")
    lines.append("| Iteration | Date | Pass Rate | Avg Score | Notes |")
    lines.append("|-----------|------|-----------|-----------|-------|")
    lines.append(f"| 1 | {TEST_DATE} | {total_pr}% | {grand_avg} | Baseline - initial test run |")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(f"*Regression report generated on {TEST_DATE} | Iteration 1 (Baseline) | Document AI Agent Testing Framework*")
    lines.append("")

    path = os.path.join(BASE_DIR, "regression_report.md")
    with open(path, "w") as f:
        f.write("\n".join(lines))
    print(f"  [OK] {path}")


def main():
    print("=" * 70)
    print("Document AI Agent - Comprehensive Test Report Generator")
    print(f"Date: {TEST_DATE} | Iteration: 1 (Baseline)")
    print("=" * 70)
    print()

    # Load all score data
    print("[1/5] Loading score data for all 11 agents...")
    all_data = {}
    for agent_id in AGENT_IDS:
        data = load_scores(agent_id)
        all_data[agent_id] = data
        print(f"  Loaded {agent_id}: {len(data)} questions")
    print()

    # Generate scorecards
    print("[2/5] Generating agent scorecards...")
    scorecards = generate_scorecards(all_data)
    print()

    # Generate optimization log
    print("[3/5] Generating optimization log...")
    generate_optimization_log(all_data, scorecards)
    print()

    # Generate summary report
    print("[4/5] Generating comprehensive summary report...")
    generate_summary_report(all_data, scorecards)
    print()

    # Generate regression report
    print("[5/5] Generating regression report...")
    generate_regression_report(all_data, scorecards)
    print()

    # Print summary
    print("=" * 70)
    print("GENERATION COMPLETE - Summary:")
    print("=" * 70)
    total_q = sum(sc["questions_tested"] for sc in scorecards.values())
    total_p = sum(sc["questions_passed"] for sc in scorecards.values())
    total_pr = round((total_p / total_q) * 100, 1)
    grand_avg = round(sum(sc["avg_weighted_score"] for sc in scorecards.values()) / len(scorecards), 2)
    print(f"  Agents:      {len(AGENT_IDS)}")
    print(f"  Questions:   {total_q}")
    print(f"  Passed:      {total_p}")
    print(f"  Failed:      {total_q - total_p}")
    print(f"  Pass Rate:   {total_pr}%")
    print(f"  Avg Score:   {grand_avg}/5.00")
    print()
    print("Files generated:")
    print(f"  - {len(AGENT_IDS)} agent scorecards in {SCORECARDS_DIR}/")
    print(f"  - {os.path.join(BASE_DIR, 'optimization_log.json')}")
    print(f"  - {os.path.join(BASE_DIR, 'test_results_summary.md')}")
    print(f"  - {os.path.join(BASE_DIR, 'regression_report.md')}")
    print()


if __name__ == "__main__":
    main()
