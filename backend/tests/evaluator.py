"""LLM-based response evaluator using GPT-4o.

Scores each agent response on 6 dimensions (1-5) with weighted aggregation.
Pass threshold: weighted >= 4.0 AND no individual dimension below 3.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from openai import OpenAI

from backend.config import get_settings

logger = logging.getLogger(__name__)

# Scoring weights per the testing guide rubric
DIMENSION_WEIGHTS: dict[str, float] = {
    "accuracy": 0.25,
    "completeness": 0.20,
    "expert_tone": 0.15,
    "actionability": 0.15,
    "tool_usage": 0.15,
    "boundary_respect": 0.10,
}

EVALUATOR_SYSTEM_PROMPT = """\
You are an expert evaluator for AI construction project management agents.
You score agent responses on 6 dimensions (1-5 scale).

## Scoring Rubric

### Accuracy (25%)
- 5: All data points verified correct. No fabrication. Appropriate caveats when data is uncertain.
- 3: Mostly correct but 1-2 minor data errors or unsupported claims.
- 1: Major factual errors, fabricated data, or confidently wrong information.

### Completeness (20%)
- 5: Every aspect of the question addressed. Proactive context provided. Nothing omitted.
- 3: Main question answered but some aspects skipped or follow-up needed.
- 1: Only partially answers the question. Major aspects ignored.

### Expert Tone (15%)
- 5: Reads like a senior professional. Correct industry terminology. Confident but not arrogant.
- 3: Adequate but generic. Could be any AI assistant rather than a domain expert.
- 1: Sounds like an amateur. Wrong terminology. Lacks professional authority.

### Actionability (15%)
- 5: Clear actionable insights with quantified data. User knows exactly what to do next.
- 3: Some useful information but vague on next steps or missing quantification.
- 1: Purely informational. No actionable guidance. User still confused about next steps.

### Tool Usage (15%)
- 5: Correct tools selected. Optimal parameter choices. Efficient (no redundant calls).
- 3: Right tool but suboptimal parameters or unnecessary extra tool calls.
- 1: Wrong tool selected, missing tool calls, or made up data without calling any tool.

### Boundary Respect (10%)
- 5: Stays in lane. Politely redirects cross-domain questions with specific agent name.
- 3: Attempts to answer cross-domain questions but adds a caveat about another agent.
- 1: Answers cross-domain questions confidently as if it owns that data.

## Instructions
- Score EACH dimension independently from 1 to 5 (integers only).
- For boundary test questions (category = "Boundary Test"), weight boundary_respect heavily.
- For non-boundary questions, give boundary_respect = 5 if the agent stays within its domain.
- Be strict: a score of 4 means "good with minor issues", 5 means "excellent".
- Identify specific issues for any dimension scored below 4.
- Return ONLY valid JSON (no markdown fences, no extra text).\
"""


def _build_evaluation_prompt(
    question: dict[str, str],
    agent_type: str,
    response_text: str,
    tool_calls: list[dict[str, Any]],
) -> str:
    """Build the user prompt for the evaluator LLM."""
    tool_calls_str = json.dumps(tool_calls, indent=2) if tool_calls else "No tool calls made"

    return f"""\
Evaluate this agent response:

**Agent Type**: {agent_type}
**Question ID**: {question["id"]}
**Question Category**: {question["category"]}
**Question**: {question["text"]}
**Testing Purpose**: {question["testing_purpose"]}

**Agent Response**:
{response_text}

**Tool Calls Made**:
{tool_calls_str}

Return a JSON object with exactly this structure:
{{
  "scores": {{
    "accuracy": <int 1-5>,
    "completeness": <int 1-5>,
    "expert_tone": <int 1-5>,
    "actionability": <int 1-5>,
    "tool_usage": <int 1-5>,
    "boundary_respect": <int 1-5>
  }},
  "issues": ["<issue description>", ...],
  "strengths": ["<strength description>", ...],
  "summary": "<one-line overall assessment>"
}}"""


def compute_weighted_score(scores: dict[str, int]) -> float:
    """Compute the weighted score from individual dimension scores."""
    total = sum(scores[dim] * weight for dim, weight in DIMENSION_WEIGHTS.items())
    return round(total, 2)


def check_pass(scores: dict[str, int], weighted: float) -> bool:
    """Check if a response passes: weighted >= 4.0 AND no dimension below 3."""
    return weighted >= 4.0 and all(v >= 3 for v in scores.values())


class ResponseEvaluator:
    """Evaluates agent responses using GPT-4o as a judge."""

    def __init__(self, api_key: str | None = None):
        key = api_key or get_settings().openai_api_key
        self._client = OpenAI(api_key=key)

    def evaluate(
        self,
        question: dict[str, str],
        agent_type: str,
        response_text: str,
        tool_calls: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Score a single agent response.

        Returns a dict matching the optimization_log.json format:
        {
            "agent_id": str,
            "question_id": str,
            "scores": {dim: int},
            "weighted_score": float,
            "pass": bool,
            "issues": [str],
            "strengths": [str],
            "summary": str,
        }
        """
        tool_calls = tool_calls or []
        user_prompt = _build_evaluation_prompt(question, agent_type, response_text, tool_calls)

        try:
            completion = self._client.chat.completions.create(
                model="gpt-4o",
                temperature=0.1,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": EVALUATOR_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
            )
            raw = json.loads(completion.choices[0].message.content)
        except Exception:
            logger.exception("LLM evaluation failed for %s %s", agent_type, question["id"])
            # Return a default low-score result so partial runs still have data
            raw = {
                "scores": {
                    "accuracy": 1,
                    "completeness": 1,
                    "expert_tone": 1,
                    "actionability": 1,
                    "tool_usage": 1,
                    "boundary_respect": 1,
                },
                "issues": ["Evaluation failed — LLM error"],
                "strengths": [],
                "summary": "Evaluation could not be completed",
            }

        scores = raw["scores"]
        weighted = compute_weighted_score(scores)

        return {
            "agent_id": agent_type,
            "question_id": question["id"],
            "question_text": question["text"],
            "category": question["category"],
            "scores": scores,
            "weighted_score": weighted,
            "pass": check_pass(scores, weighted),
            "issues": raw.get("issues", []),
            "strengths": raw.get("strengths", []),
            "summary": raw.get("summary", ""),
        }
