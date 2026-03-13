"""Data aggregation utilities for the analysis sub-graph.

Pure-Python transforms that operate on lists of dicts (raw records).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any


def group_by(data: list[dict], key: str) -> dict[str, list[dict]]:
    """Group a list of dicts by a given key.

    Returns a dict mapping each distinct key value to its list of records.
    Records where *key* is missing or ``None`` are grouped under ``"Unknown"``.
    """
    groups: dict[str, list[dict]] = defaultdict(list)
    for item in data:
        group_key = item.get(key) or "Unknown"
        groups[str(group_key)].append(item)
    return dict(groups)


def count_by(data: list[dict], key: str) -> dict[str, int]:
    """Count records by distinct values of *key*.

    Returns ``{value: count}`` sorted descending by count.
    """
    counts: dict[str, int] = defaultdict(int)
    for item in data:
        val = item.get(key) or "Unknown"
        counts[str(val)] += 1
    return dict(sorted(counts.items(), key=lambda x: x[1], reverse=True))


def trend_by_month(
    data: list[dict],
    date_field: str,
    value_field: str | None = None,
) -> list[dict[str, Any]]:
    """Aggregate records into monthly buckets.

    If *value_field* is ``None`` each record counts as 1 (i.e. monthly counts).
    Otherwise the values are summed per month.

    Returns a list of ``{"month": "YYYY-MM", "value": <number>}`` sorted
    chronologically.
    """
    buckets: dict[str, float] = defaultdict(float)

    for item in data:
        raw_date = item.get(date_field)
        if not raw_date:
            continue

        # Handle both ISO strings and common date formats
        month_key = _parse_month(raw_date)
        if not month_key:
            continue

        if value_field is None:
            buckets[month_key] += 1
        else:
            val = item.get(value_field)
            if isinstance(val, (int, float)):
                buckets[month_key] += val

    return [
        {"month": k, "value": v}
        for k, v in sorted(buckets.items())
    ]


def top_n(
    data: list[dict],
    sort_key: str,
    n: int = 10,
    reverse: bool = True,
) -> list[dict]:
    """Return the top *n* records sorted by *sort_key*.

    *reverse=True* (default) returns highest first.
    Records missing *sort_key* are treated as 0.
    """
    return sorted(
        data,
        key=lambda x: x.get(sort_key, 0) if isinstance(x.get(sort_key, 0), (int, float)) else 0,
        reverse=reverse,
    )[:n]


def percentage_breakdown(data: list[dict], key: str) -> list[dict[str, Any]]:
    """Return ``[{label, count, percentage}]`` for each distinct value of *key*."""
    counts = count_by(data, key)
    total = sum(counts.values()) or 1
    return [
        {
            "label": label,
            "count": count,
            "percentage": round(count / total * 100, 1),
        }
        for label, count in counts.items()
    ]


def summary(
    data: list[dict],
    key: str = "",
    value_field: str | None = None,
) -> dict[str, Any]:
    """Produce a KPI-friendly summary dict from raw records.

    Returns {"total": N, "<category>": count, "unique_<key>": M, ...}.
    """
    result: dict[str, Any] = {"total": len(data)}
    if key:
        counts = count_by(data, key)
        for k, v in counts.items():
            result[k] = v
        result[f"unique_{key}"] = len(counts)
    if value_field:
        vals = [item[value_field] for item in data
                if isinstance(item.get(value_field), (int, float))]
        if vals:
            result["sum"] = sum(vals)
            result["average"] = round(sum(vals) / len(vals), 2)
    return result


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_DATE_FORMATS = [
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%S.%f",
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%m/%d/%Y",
]


def _parse_month(raw: Any) -> str | None:
    """Try to parse *raw* into a ``YYYY-MM`` string."""
    if isinstance(raw, datetime):
        return raw.strftime("%Y-%m")

    if not isinstance(raw, str):
        return None

    # Strip trailing 'Z' or timezone offset for simpler parsing
    clean = raw.strip().rstrip("Z")
    if "+" in clean[10:]:
        clean = clean[: clean.index("+", 10)]

    for fmt in _DATE_FORMATS:
        try:
            dt = datetime.strptime(clean[:len(datetime.now().strftime(fmt))], fmt)
            return dt.strftime("%Y-%m")
        except (ValueError, IndexError):
            continue

    return None
