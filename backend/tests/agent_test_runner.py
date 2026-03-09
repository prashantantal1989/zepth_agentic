"""Agent Test Runner — sends test questions to the live API and evaluates responses.

Usage:
    python -m backend.tests.agent_test_runner --agent all
    python -m backend.tests.agent_test_runner --agent doc_register
    python -m backend.tests.agent_test_runner --agent rfi --project-id 67
    python -m backend.tests.agent_test_runner --agent doc_register --project-id 67 --client-id 1
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from backend.auth.manager import AuthManager
from backend.auth.schemas import AuthConfig
from backend.config import get_settings
from backend.tests.evaluator import (
    DIMENSION_WEIGHTS,
    ResponseEvaluator,
    compute_weighted_score,
)
from backend.tests.test_questions import AGENT_EXECUTION_ORDER, AGENT_TEST_QUESTIONS

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
logger = logging.getLogger(__name__)

RESULTS_DIR = Path(__file__).resolve().parent.parent.parent / "test_results"
API_BASE = "http://localhost:8000"
QUESTION_TIMEOUT = 120  # seconds per question
DELAY_BETWEEN_QUESTIONS = 2  # seconds
MAX_RETRIES = 2


# ── Auth helper ─────────────────────────────────────────────────────────


def get_auth_context(email: str | None = None, password: str | None = None) -> dict[str, Any]:
    """Login via AuthManager and return token, user_id, client_id."""
    settings = get_settings()
    config = AuthConfig(
        email=email or settings.zepth_email,
        password=password or settings.zepth_password,
        subdomain=settings.zepth_subdomain,
        base_url=settings.zepth_base_url,
        platform="web",
    )
    auth = AuthManager(config)
    info = auth.login()
    logger.info(
        "Authenticated as user_id=%s client_id=%s",
        info["user_id"],
        info["client_id"],
    )
    return {
        "token": info["token"],
        "user_id": str(info["user_id"]),
        "client_id": str(info["client_id"]),
    }


# ── API caller ──────────────────────────────────────────────────────────


def send_question(
    client: httpx.Client,
    question_text: str,
    agent_type: str,
    project_id: str,
    auth_ctx: dict[str, str],
) -> dict[str, Any]:
    """POST a question to /api/agent/chat with retry on 5xx."""
    payload = {
        "query": question_text,
        "project_id": project_id,
        "history": [],
        "token": auth_ctx["token"],
        "user_id": auth_ctx["user_id"],
        "client_id": auth_ctx["client_id"],
        "agent_type": agent_type,
    }

    last_exc: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 2):
        try:
            resp = client.post(
                f"{API_BASE}/api/agent/chat",
                json=payload,
                timeout=QUESTION_TIMEOUT,
            )
            if resp.status_code >= 500 and attempt <= MAX_RETRIES:
                logger.warning(
                    "Server error %s on attempt %d — retrying in 5s",
                    resp.status_code,
                    attempt,
                )
                time.sleep(5)
                continue
            if resp.status_code >= 500:
                # All retries exhausted on a 5xx — extract detail and
                # return an error dict instead of raising.
                detail = resp.text
                try:
                    detail = resp.json().get("detail", resp.text)
                except Exception:
                    pass
                logger.error(
                    "Server error %s after %d attempts: %s",
                    resp.status_code,
                    attempt,
                    detail,
                )
                return {
                    "agent": agent_type,
                    "mode": "qa",
                    "project_id": project_id,
                    "query": question_text,
                    "response": {
                        "text": f"ERROR {resp.status_code}: {detail}",
                        "tool_calls": [],
                    },
                }
            resp.raise_for_status()
            return resp.json()
        except httpx.TimeoutException as exc:
            last_exc = exc
            if attempt <= MAX_RETRIES:
                logger.warning("Timeout on attempt %d — retrying", attempt)
                time.sleep(3)
                continue
        except httpx.HTTPStatusError as exc:
            last_exc = exc
            if exc.response.status_code >= 500 and attempt <= MAX_RETRIES:
                time.sleep(5)
                continue
            # Non-5xx HTTP error or 5xx with retries exhausted —
            # extract detail and return error dict instead of raising.
            detail = exc.response.text
            try:
                detail = exc.response.json().get("detail", exc.response.text)
            except Exception:
                pass
            logger.error(
                "HTTP %s after %d attempts: %s",
                exc.response.status_code,
                attempt,
                detail,
            )
            return {
                "agent": agent_type,
                "mode": "qa",
                "project_id": project_id,
                "query": question_text,
                "response": {
                    "text": f"ERROR {exc.response.status_code}: {detail}",
                    "tool_calls": [],
                },
            }

    # All retries exhausted
    return {
        "agent": agent_type,
        "mode": "qa",
        "project_id": project_id,
        "query": question_text,
        "response": {
            "text": f"ERROR: Request failed after {MAX_RETRIES + 1} attempts — {last_exc}",
            "tool_calls": [],
        },
    }


# ── Report generation ───────────────────────────────────────────────────


def write_agent_scores(agent_type: str, results: list[dict[str, Any]]) -> Path:
    """Write per-question scores JSON for one agent."""
    out = RESULTS_DIR / f"{agent_type}_scores.json"
    out.write_text(json.dumps(results, indent=2))
    logger.info("Wrote %s", out)
    return out


def write_summary(all_results: dict[str, list[dict[str, Any]]]) -> Path:
    """Write a Markdown summary table across all tested agents."""
    lines: list[str] = [
        "# Agent Test Results Summary",
        f"\nGenerated: {datetime.now(timezone.utc).isoformat()}",
        "",
    ]

    # Overall table
    lines.append("## Overall Scores\n")
    lines.append(
        "| Agent | Questions | Passed | Failed | Avg Weighted | Min Weighted |"
    )
    lines.append(
        "|-------|-----------|--------|--------|--------------|--------------|"
    )

    grand_pass = 0
    grand_total = 0

    for agent_type, results in all_results.items():
        passed = sum(1 for r in results if r["pass"])
        failed = len(results) - passed
        avg_w = sum(r["weighted_score"] for r in results) / len(results) if results else 0
        min_w = min(r["weighted_score"] for r in results) if results else 0
        grand_pass += passed
        grand_total += len(results)
        lines.append(
            f"| {agent_type} | {len(results)} | {passed} | {failed} "
            f"| {avg_w:.2f} | {min_w:.2f} |"
        )

    lines.append(
        f"\n**Total: {grand_pass}/{grand_total} passed "
        f"({grand_pass / grand_total * 100:.1f}%)**\n"
        if grand_total
        else ""
    )

    # Per-agent dimension breakdown
    for agent_type, results in all_results.items():
        lines.append(f"## {agent_type}\n")
        lines.append(
            "| Q# | Category | Acc | Comp | Tone | Action | Tool | Boundary | Weighted | Pass |"
        )
        lines.append(
            "|----|----------|-----|------|------|--------|------|----------|----------|------|"
        )
        for r in results:
            s = r["scores"]
            p = "PASS" if r["pass"] else "FAIL"
            lines.append(
                f"| {r['question_id']} | {r['category']} "
                f"| {s['accuracy']} | {s['completeness']} | {s['expert_tone']} "
                f"| {s['actionability']} | {s['tool_usage']} | {s['boundary_respect']} "
                f"| {r['weighted_score']:.2f} | {p} |"
            )

        # Failing questions detail
        failures = [r for r in results if not r["pass"]]
        if failures:
            lines.append(f"\n### Failing Questions ({len(failures)})\n")
            for r in failures:
                lines.append(f"**{r['question_id']}** ({r['category']}) — Weighted: {r['weighted_score']:.2f}")
                for issue in r.get("issues", []):
                    lines.append(f"  - {issue}")
                lines.append("")
        else:
            lines.append("\nAll questions passed.\n")

    out = RESULTS_DIR / "summary.md"
    out.write_text("\n".join(lines))
    logger.info("Wrote %s", out)
    return out


def write_optimization_log(all_results: dict[str, list[dict[str, Any]]]) -> Path:
    """Write optimization_log.json in the format specified by the testing guide."""
    log: list[dict[str, Any]] = []

    for agent_type, results in all_results.items():
        passed = sum(1 for r in results if r["pass"])
        failed_qs = [r["question_id"] for r in results if not r["pass"]]
        avg = sum(r["weighted_score"] for r in results) / len(results) if results else 0

        log.append(
            {
                "agent_id": agent_type,
                "iterations": [
                    {
                        "iteration": 1,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "questions_tested": len(results),
                        "questions_passed": passed,
                        "questions_failed": len(results) - passed,
                        "avg_weighted_score": round(avg, 2),
                        "changes_made": [],
                        "failing_questions": failed_qs,
                        "per_question_scores": results,
                    }
                ],
            }
        )

    out = RESULTS_DIR / "optimization_log.json"
    out.write_text(json.dumps(log, indent=2))
    logger.info("Wrote %s", out)
    return out


# ── Main runner ─────────────────────────────────────────────────────────


def run_agent_test(
    agent_type: str,
    project_id: str,
    auth_ctx: dict[str, str],
    evaluator: ResponseEvaluator,
    client: httpx.Client,
) -> list[dict[str, Any]]:
    """Run 25 test questions for a single agent and return scored results."""
    questions = AGENT_TEST_QUESTIONS[agent_type]
    results: list[dict[str, Any]] = []

    logger.info(
        "━━━ Testing %s (%d questions) ━━━",
        agent_type,
        len(questions),
    )

    for i, q in enumerate(questions, 1):
        logger.info("[%s] %d/25  %s — %s", agent_type, i, q["id"], q["category"])

        # Send question to agent API
        start = time.time()
        api_response = send_question(client, q["text"], agent_type, project_id, auth_ctx)
        elapsed = time.time() - start

        response_data = api_response.get("response", {})
        response_text = response_data.get("text", "")
        tool_calls = response_data.get("tool_calls", [])

        logger.info(
            "  Response received (%.1fs, %d chars, %d tool calls)",
            elapsed,
            len(response_text),
            len(tool_calls),
        )

        # Evaluate response
        evaluation = evaluator.evaluate(
            question=q,
            agent_type=agent_type,
            response_text=response_text,
            tool_calls=tool_calls,
        )

        # Attach metadata
        evaluation["response_time_s"] = round(elapsed, 2)
        evaluation["response_length"] = len(response_text)
        evaluation["tool_call_count"] = len(tool_calls)
        evaluation["tool_calls"] = tool_calls
        evaluation["iteration"] = 1

        status = "PASS" if evaluation["pass"] else "FAIL"
        logger.info(
            "  Score: %.2f [%s]  Acc=%d Comp=%d Tone=%d Act=%d Tool=%d Bound=%d",
            evaluation["weighted_score"],
            status,
            evaluation["scores"]["accuracy"],
            evaluation["scores"]["completeness"],
            evaluation["scores"]["expert_tone"],
            evaluation["scores"]["actionability"],
            evaluation["scores"]["tool_usage"],
            evaluation["scores"]["boundary_respect"],
        )

        results.append(evaluation)

        # Save partial results after each question (crash safety)
        write_agent_scores(agent_type, results)

        # Rate limiting
        if i < len(questions):
            time.sleep(DELAY_BETWEEN_QUESTIONS)

    # Final summary for this agent
    passed = sum(1 for r in results if r["pass"])
    avg = sum(r["weighted_score"] for r in results) / len(results) if results else 0
    logger.info(
        "━━━ %s complete: %d/25 passed, avg weighted=%.2f ━━━",
        agent_type,
        passed,
        avg,
    )

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Zepth Agent Test Runner")
    parser.add_argument(
        "--agent",
        default="all",
        help='Agent to test: "all" or a specific agent_type (e.g. doc_register)',
    )
    parser.add_argument(
        "--project-id",
        default=None,
        help="Project ID to use (default: from .env DEFAULT_PROJECT_ID)",
    )
    parser.add_argument(
        "--client-id",
        default=None,
        help="Override client_id from login (e.g. --client-id 1)",
    )
    parser.add_argument(
        "--user-id",
        default=None,
        help="Override user_id from login (e.g. --user-id 108)",
    )
    parser.add_argument(
        "--email",
        default=None,
        help="Override login email (default: from .env ZEPTH_EMAIL)",
    )
    parser.add_argument(
        "--password",
        default=None,
        help="Override login password (default: from .env ZEPTH_PASSWORD)",
    )
    args = parser.parse_args()

    settings = get_settings()
    project_id = args.project_id or str(settings.default_project_id)

    # Determine which agents to test
    if args.agent == "all":
        agents_to_test = AGENT_EXECUTION_ORDER
    else:
        if args.agent not in AGENT_TEST_QUESTIONS:
            print(f"Unknown agent: {args.agent!r}")
            print(f"Available: {', '.join(AGENT_EXECUTION_ORDER)}")
            sys.exit(1)
        agents_to_test = [args.agent]

    # Setup
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    auth_ctx = get_auth_context(email=args.email, password=args.password)
    if args.client_id:
        logger.info(
            "Overriding client_id: %s → %s",
            auth_ctx["client_id"],
            args.client_id,
        )
        auth_ctx["client_id"] = args.client_id
    if args.user_id:
        logger.info(
            "Overriding user_id: %s → %s",
            auth_ctx.get("user_id"),
            args.user_id,
        )
        auth_ctx["user_id"] = args.user_id
    evaluator = ResponseEvaluator()
    client = httpx.Client(timeout=httpx.Timeout(connect=30.0, read=QUESTION_TIMEOUT, write=30.0, pool=30.0))

    logger.info("Project ID: %s", project_id)
    logger.info("Agents to test: %s", agents_to_test)
    logger.info("Results directory: %s", RESULTS_DIR)

    all_results: dict[str, list[dict[str, Any]]] = {}

    try:
        for agent_type in agents_to_test:
            results = run_agent_test(agent_type, project_id, auth_ctx, evaluator, client)
            all_results[agent_type] = results

            # Write per-agent scores
            write_agent_scores(agent_type, results)
    except KeyboardInterrupt:
        logger.warning("Interrupted — saving partial results")
    finally:
        client.close()

        if all_results:
            write_summary(all_results)
            write_optimization_log(all_results)

            # Print quick summary
            print("\n" + "=" * 60)
            print("TEST RESULTS SUMMARY")
            print("=" * 60)
            for agent_type, results in all_results.items():
                passed = sum(1 for r in results if r["pass"])
                avg = (
                    sum(r["weighted_score"] for r in results) / len(results)
                    if results
                    else 0
                )
                print(f"  {agent_type:25s}  {passed:2d}/25 passed  avg={avg:.2f}")
            print("=" * 60)
            print(f"Results saved to: {RESULTS_DIR}")


if __name__ == "__main__":
    main()
