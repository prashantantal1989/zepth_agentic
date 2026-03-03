"""Build KPI card sections for analysis reports."""

from __future__ import annotations

from typing import Any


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
        if isinstance(raw, dict):
            value = raw.get(value_field, 0)
            prev = raw.get(card_spec.get("previous_value_field", ""), None)
        elif isinstance(raw, list) and raw:
            value = raw[0].get(value_field, 0) if raw else 0
            prev = raw[0].get(card_spec.get("previous_value_field", ""), None) if raw else None
        else:
            value = card_spec.get("value", 0)
            prev = card_spec.get("previous_value")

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
