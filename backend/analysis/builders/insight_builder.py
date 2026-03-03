"""Generate narrative insight sections using an LLM."""

from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


async def generate_insight(
    prompt: str,
    datasets: dict,
    query: str,
    llm: Any,
) -> dict[str, Any]:
    """Generate a narrative insight block using the LLM.

    Returns a section dict with type="insight".
    """
    # Build a compact data summary for the LLM (avoid token bloat)
    data_summary = _summarize_datasets(datasets)

    system_msg = (
        "You are a construction project analytics expert. "
        "Generate a concise, actionable insight based on the data provided. "
        "Reply ONLY with valid JSON in this format:\n"
        '{"narrative": "...", "severity": "info|warning|critical", '
        '"highlights": [{"metric": "...", "value": "...", "trend": "up|down|stable", "change": "..."}]}'
    )

    user_msg = (
        f"User query: {query}\n\n"
        f"Analysis prompt: {prompt}\n\n"
        f"Data summary:\n{data_summary}"
    )

    try:
        response = await llm.ainvoke([
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_msg},
        ])
        content = response.content.strip()

        # Extract JSON from possible markdown code fences
        if "```" in content:
            start = content.index("{")
            end = content.rindex("}") + 1
            content = content[start:end]

        parsed = json.loads(content)

        return {
            "type": "insight",
            "title": prompt,
            "narrative": parsed.get("narrative", ""),
            "severity": parsed.get("severity", "info"),
            "highlights": parsed.get("highlights", []),
        }
    except Exception as exc:
        logger.warning("Insight generation failed: %s", exc)
        return {
            "type": "insight",
            "title": prompt,
            "narrative": "Unable to generate insight at this time.",
            "severity": "info",
            "highlights": [],
        }


def _summarize_datasets(datasets: dict, max_items: int = 20) -> str:
    """Create a compact text summary of datasets for the LLM context."""
    parts = []
    for key, data in datasets.items():
        if isinstance(data, list):
            count = len(data)
            sample = data[:max_items]
            parts.append(f"[{key}] ({count} records): {json.dumps(sample, default=str)}")
        elif isinstance(data, dict):
            parts.append(f"[{key}]: {json.dumps(data, default=str)}")
        else:
            parts.append(f"[{key}]: {data}")
    return "\n".join(parts)
