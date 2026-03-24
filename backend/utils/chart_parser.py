"""Extract structured chart data from LLM text responses.

The LLM is prompted to embed chart specifications as fenced ``chart`` JSON
blocks inside its markdown output.  This module finds those blocks, parses
them, and returns the cleaned text (with blocks removed) alongside a list of
chart dicts ready for the frontend.

Invalid JSON blocks are left in the text as-is (graceful degradation).
"""

from __future__ import annotations

import json
import re

# Matches ```chart\n{...}\n``` blocks (with optional trailing whitespace).
_CHART_BLOCK_RE = re.compile(
    r"```chart\s*\n(.*?)\n\s*```",
    re.DOTALL,
)


def extract_charts(text: str) -> tuple[str, list[dict]]:
    """Parse ``chart`` fenced blocks out of *text*.

    Returns
    -------
    (cleaned_text, charts)
        *cleaned_text* has all valid chart blocks removed (with surrounding
        whitespace collapsed).  *charts* is a list of parsed JSON dicts.
    """
    charts: list[dict] = []
    spans_to_remove: list[tuple[int, int]] = []

    for match in _CHART_BLOCK_RE.finditer(text):
        raw_json = match.group(1).strip()
        try:
            chart = json.loads(raw_json)
        except (json.JSONDecodeError, ValueError):
            # Invalid JSON — leave the block in the text for the user to see.
            continue

        charts.append(chart)
        spans_to_remove.append((match.start(), match.end()))

    if not spans_to_remove:
        return text, charts

    # Remove matched blocks from text (iterate in reverse to preserve offsets).
    parts: list[str] = []
    prev = 0
    for start, end in spans_to_remove:
        parts.append(text[prev:start])
        prev = end
    parts.append(text[prev:])

    cleaned = "".join(parts)
    # Collapse multiple blank lines left by removal into at most two newlines.
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()

    return cleaned, charts


_DRAFT_BLOCK_RE = re.compile(
    r"```draft\s*\n(.*?)\n\s*```",
    re.DOTALL,
)


def extract_draft(text: str) -> tuple[str, dict | None]:
    """Parse a single ``draft`` fenced block out of *text*.

    Returns (cleaned_text, draft_data_or_None).
    cleaned_text has the draft block removed. draft_data is the parsed JSON dict.
    """
    draft_data: dict | None = None
    span_to_remove: tuple[int, int] | None = None

    for match in _DRAFT_BLOCK_RE.finditer(text):
        raw_json = match.group(1).strip()
        try:
            parsed = json.loads(raw_json)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(parsed, dict):
            draft_data = parsed
            span_to_remove = (match.start(), match.end())
            break  # Only first valid block

    if span_to_remove is None:
        return text, None

    start, end = span_to_remove
    cleaned = text[:start] + text[end:]
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned, draft_data
