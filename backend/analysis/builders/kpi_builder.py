"""Build KPI card sections for analysis reports."""

from __future__ import annotations

from typing import Any

_TOTAL_FIELDS = frozenset({
    "total", "count", "sum", "all", "total_count", "grand_total",
})


def _resolve_value(raw, value_field: str, card_spec: dict):
    """Smart value resolution handling dict (count_by), list, and summary data."""
    if isinstance(raw, dict):
        if value_field in raw:
            return raw[value_field]
        # Aggregate name → sum all numeric values
        if value_field.lower() in _TOTAL_FIELDS:
            nums = [v for v in raw.values() if isinstance(v, (int, float))]
            if nums:
                return sum(nums)
        return card_spec.get("value", 0)

    if isinstance(raw, list):
        if value_field.lower() in _TOTAL_FIELDS:
            return len(raw)
        if raw and isinstance(raw[0], dict) and value_field in raw[0]:
            return raw[0][value_field]
        return len(raw) if raw else card_spec.get("value", 0)

    return card_spec.get("value", 0)


def _resolve_prev(raw, card_spec: dict):
    """Resolve previous value for trend calculation."""
    prev_field = card_spec.get("previous_value_field", "")
    if not prev_field:
        return card_spec.get("previous_value")

    if isinstance(raw, dict):
        return raw.get(prev_field)
    if isinstance(raw, list) and raw and isinstance(raw[0], dict):
        return raw[0].get(prev_field)
    return card_spec.get("previous_value")


def build_kpi_section(
    spec: dict,
    datasets: dict,
) -> dict[str, Any]:
    """Build a KPI card section from an analysis spec.

    Parameters
    ----------
    spec : dict
        Expected keys:
        - data_source: str (key into *datasets*)
        - title: str
        - cards: list[dict] — each has:
            - label: str
            - value_field: str (field in dataset to use as value)
            - format: str (optional — "number", "percentage", "currency")
            - previous_value_field: str (optional — for trend calculation)
    datasets : dict
        Keyed by data_source name.
    """
    data_key = spec.get("data_source", "")
    title = spec.get("title", "Key Metrics")
    subtitle = spec.get("subtitle", "")
    raw = datasets.get(data_key, {})
    card_specs = spec.get("cards", [])

    cards = []
    for card_spec in card_specs:
        label = card_spec.get("label", "")
        value_field = card_spec.get("value_field", "")
        fmt = card_spec.get("format", "number")

        # Resolve value from dataset
        value = _resolve_value(raw, value_field, card_spec)
        prev = _resolve_prev(raw, card_spec)

        # Calculate trend
        trend = "stable"
        change = None
        if prev is not None and isinstance(prev, (int, float)) and isinstance(value, (int, float)):
            if value > prev:
                trend = "up"
            elif value < prev:
                trend = "down"
            if prev != 0:
                change = round(((value - prev) / prev) * 100, 1)

        # Format display value
        display_value = _format_value(value, fmt)

        cards.append({
            "label": label,
            "value": display_value,
            "rawValue": value,
            "trend": trend,
            "change": f"{change:+.1f}%" if change is not None else None,
            "format": fmt,
        })

    return {
        "type": "kpi_card",
        "title": title,
        "subtitle": subtitle,
        "cards": cards,
    }


def _format_value(value: Any, fmt: str) -> str:
    """Format a value for display."""
    if value is None:
        return "—"
    if fmt == "percentage":
        return f"{value}%"
    if fmt == "currency":
        return f"${value:,.2f}" if isinstance(value, (int, float)) else str(value)
    if isinstance(value, float):
        return f"{value:,.1f}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)
