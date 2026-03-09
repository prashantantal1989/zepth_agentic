#!/usr/bin/env python3
"""
Generate per-agent test result markdown files from score JSONs.

Reads test_results/{agent}_scores.json and writes test_agent/{agent}_result.md
"""

import json
import os
from datetime import date
from pathlib import Path

# Config
PROJECT_ID = 36
CLIENT_ID = 1552
USER_ID = 108
EMAIL = "ps@prasoon.design"
PASSWORD = "user@123"
PASS_THRESHOLD = 3.5

BASE_DIR = Path(__file__).resolve().parent.parent
SCORES_DIR = BASE_DIR / "test_results"
OUTPUT_DIR = BASE_DIR / "test_agent"

AGENTS = {
    "doc_register": "Document Register",
    "rfi": "RFI (Request for Information)",
    "submittal": "Submittal",
    "authority_approval": "Authority Approval",
    "risk_module": "Risk Module",
    "mail": "Mail",
    "transmittal": "Transmittal",
    "dubai_building_code": "Dubai Building Code",
    "fidic_contract": "FIDIC Contract",
    "green_building": "Green Building",
    "osh_code": "OSH Code",
}

DIMENSIONS = [
    "accuracy",
    "completeness",
    "expert_tone",
    "actionability",
    "tool_usage",
    "boundary_respect",
]

DIMENSION_LABELS = {
    "accuracy": "Accuracy",
    "completeness": "Completeness",
    "expert_tone": "Expert Tone",
    "actionability": "Actionability",
    "tool_usage": "Tool Usage",
    "boundary_respect": "Boundary Respect",
}


def load_scores(agent_id: str) -> list[dict]:
    path = SCORES_DIR / f"{agent_id}_scores.json"
    if not path.exists():
        print(f"  WARNING: {path} not found, skipping")
        return []
    with open(path) as f:
        return json.load(f)


def status_icon(score: float) -> str:
    if score >= 4.0:
        return "PASS"
    elif score >= 3.0:
        return "WARN"
    else:
        return "FAIL"


def generate_md(agent_id: str, display_name: str, questions: list[dict]) -> str:
    today = date.today().isoformat()
    total = len(questions)
    passed = sum(1 for q in questions if q.get("pass", False))
    failed = total - passed
    pass_rate = (passed / total * 100) if total > 0 else 0

    scores_all = [q["weighted_score"] for q in questions]
    avg_score = sum(scores_all) / len(scores_all) if scores_all else 0

    # Dimension averages
    dim_avgs = {}
    for dim in DIMENSIONS:
        vals = [q["scores"].get(dim, 0) for q in questions]
        dim_avgs[dim] = sum(vals) / len(vals) if vals else 0

    lines = []
    lines.append(f"# {display_name} — Test Results\n")
    lines.append(
        f"**Date:** {today} | **Project ID:** {PROJECT_ID} | **Client ID:** {CLIENT_ID} | **User ID:** {USER_ID}\n"
    )

    # Summary table
    lines.append("## Summary\n")
    lines.append("| Metric | Value |")
    lines.append("|--------|-------|")
    lines.append(f"| Questions Tested | {total} |")
    lines.append(f"| Passed | {passed} |")
    lines.append(f"| Failed | {failed} |")
    lines.append(f"| Pass Rate | {pass_rate:.1f}% |")
    lines.append(f"| Avg Score | {avg_score:.2f} / 5.00 |")
    lines.append("")

    # Run command
    lines.append("## Run Command\n")
    lines.append("```bash")
    lines.append(
        f'python3 -m backend.tests.agent_test_runner --agent {agent_id} '
        f'--project-id {PROJECT_ID} --client-id {CLIENT_ID} --user-id {USER_ID} '
        f'--email "{EMAIL}" --password "{PASSWORD}"'
    )
    lines.append("```\n")

    # Dimension averages
    lines.append("## Dimension Averages\n")
    lines.append("| Dimension | Avg Score | Status |")
    lines.append("|-----------|-----------|--------|")
    for dim in DIMENSIONS:
        avg = dim_avgs[dim]
        status = status_icon(avg)
        lines.append(f"| {DIMENSION_LABELS[dim]} | {avg:.2f} | {status} |")
    lines.append("")

    # Question-by-question table
    lines.append("## Question-by-Question Results\n")
    lines.append("| # | Category | Question | Score | Result | Issues |")
    lines.append("|---|----------|----------|-------|--------|--------|")
    for q in questions:
        qid = q["question_id"]
        cat = q.get("category", "—")
        text = q["question_text"]
        # Truncate long questions for table
        short_text = (text[:60] + "...") if len(text) > 60 else text
        score = q["weighted_score"]
        result = "PASS" if q.get("pass", False) else "FAIL"
        issues = q.get("issues", [])
        issues_str = "; ".join(issues[:2]) if issues else "—"
        # Escape pipes in text
        short_text = short_text.replace("|", "\\|")
        issues_str = issues_str.replace("|", "\\|")
        lines.append(
            f"| {qid} | {cat} | {short_text} | {score:.2f} | {result} | {issues_str} |"
        )
    lines.append("")

    # Failing questions detail
    failing = [q for q in questions if not q.get("pass", False)]
    if failing:
        lines.append("## Failing Questions — Detail\n")
        for q in failing:
            qid = q["question_id"]
            cat = q.get("category", "—")
            score = q["weighted_score"]
            lines.append(f"### {qid} — {cat} (Score: {score:.2f})\n")
            lines.append(f"**Question:** {q['question_text']}\n")
            lines.append(f"**Summary:** {q.get('summary', '—')}\n")

            issues = q.get("issues", [])
            if issues:
                lines.append("**Issues:**")
                for issue in issues:
                    lines.append(f"- {issue}")
                lines.append("")

            strengths = q.get("strengths", [])
            if strengths:
                lines.append("**Strengths:**")
                for s in strengths:
                    lines.append(f"- {s}")
                lines.append("")

    # Passing questions
    passing = [q for q in questions if q.get("pass", False)]
    if passing:
        lines.append("## Passing Questions\n")
        for q in passing:
            qid = q["question_id"]
            cat = q.get("category", "—")
            score = q["weighted_score"]
            lines.append(f"### {qid} — {cat} (Score: {score:.2f})\n")
            lines.append(f"**Question:** {q['question_text']}\n")

            strengths = q.get("strengths", [])
            if strengths:
                lines.append("**Strengths:**")
                for s in strengths:
                    lines.append(f"- {s}")
                lines.append("")

    return "\n".join(lines)


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for agent_id, display_name in AGENTS.items():
        print(f"Generating {agent_id}_result.md ...")
        questions = load_scores(agent_id)
        if not questions:
            continue
        md = generate_md(agent_id, display_name, questions)
        out_path = OUTPUT_DIR / f"{agent_id}_result.md"
        out_path.write_text(md)
        total = len(questions)
        passed = sum(1 for q in questions if q.get("pass", False))
        print(f"  -> {passed}/{total} passed")

    print("\nDone. Result files written to test_agent/")


if __name__ == "__main__":
    main()
