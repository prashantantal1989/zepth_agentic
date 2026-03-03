"""Build Syncfusion-compatible chart configurations from analysis specs."""

from __future__ import annotations

from typing import Any

DEFAULT_PALETTE = [
    "#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#6b7280",
    "#8b5cf6", "#0891b2", "#d946ef", "#f97316", "#14b8a6",
]

CHART_TYPE_MAP = {
    "line": "Line",
    "bar": "Bar",
    "column": "Column",
    "stacked_bar": "StackingBar",
    "stacked_column": "StackingColumn",
    "pie": "Pie",
    "doughnut": "Doughnut",
}


def build_chart_section(
    spec: dict,
    datasets: dict,
) -> dict[str, Any]:
    """Build a Syncfusion-ready chart config from an analysis spec.

    Parameters
    ----------
    spec : dict
        From the analysis plan. Expected keys:
        - chart_type: str (line, bar, column, stacked_bar, stacked_column, pie, doughnut)
        - data_source: str (key into *datasets*)
        - title: str
        - x_field: str (optional, default "x")
        - y_field: str (optional, default "y")
        - series_field: str (optional, for multi-series)
        - color_field: str (optional)
    datasets : dict
        Keyed by data_source name, each value is a list of dicts or a dict.

    Returns
    -------
    dict
        A complete chart section ready for the frontend renderer.
    """
    chart_type = spec.get("chart_type", "column")
    data_key = spec.get("data_source", "")
    title = spec.get("title", "Chart")
    subtitle = spec.get("subtitle", "")
    x_field = spec.get("x_field", "x")
    y_field = spec.get("y_field", "y")

    raw = datasets.get(data_key, [])

    # Accumulation charts (pie/doughnut)
    if chart_type in ("pie", "doughnut"):
        return _build_accumulation_chart(spec, raw, title, subtitle, x_field, y_field)

    # Cartesian charts
    syncfusion_type = CHART_TYPE_MAP.get(chart_type, "Column")
    series_field = spec.get("series_field")

    if series_field and isinstance(raw, dict):
        # Multi-series: raw is {series_name: [{x, y}, ...]}
        series = []
        for idx, (name, data_source) in enumerate(raw.items()):
            series.append({
                "name": name,
                "dataSource": data_source if isinstance(data_source, list) else [],
                "xName": x_field,
                "yName": y_field,
                "type": syncfusion_type,
                "fill": DEFAULT_PALETTE[idx % len(DEFAULT_PALETTE)],
            })
    elif isinstance(raw, list):
        # Single series
        for idx, item in enumerate(raw):
            if "fill" not in item:
                item["fill"] = item.get("color") or DEFAULT_PALETTE[idx % len(DEFAULT_PALETTE)]
        series = [{
            "dataSource": raw,
            "xName": x_field,
            "yName": y_field,
            "type": syncfusion_type,
            "pointColorMapping": "fill",
        }]
    else:
        series = []

    chart_config = {
        "title": title,
        "subtitle": subtitle,
        "chartType": chart_type,
        "primaryXAxis": {
            "valueType": "Category",
            "labelStyle": {"size": "11px", "color": "#6b7280"},
            "majorGridLines": {"width": 0},
        },
        "primaryYAxis": {
            "minimum": 0,
            "labelStyle": {"size": "11px", "color": "#9ca3af"},
            "majorGridLines": {"width": 1, "color": "#f3f4f6", "dashArray": "4"},
        },
        "series": series,
        "tooltip": {"enable": True},
        "legendSettings": {"visible": len(series) > 1},
        "palette": DEFAULT_PALETTE,
    }

    return {
        "type": "chart",
        "title": title,
        "subtitle": subtitle,
        "chart_config": chart_config,
    }


def _build_accumulation_chart(
    spec: dict,
    raw: list | dict,
    title: str,
    subtitle: str,
    x_field: str,
    y_field: str,
) -> dict[str, Any]:
    """Build a pie/doughnut chart config."""
    data_source = raw if isinstance(raw, list) else []

    for idx, item in enumerate(data_source):
        if "fill" not in item and "color" not in item:
            item["color"] = DEFAULT_PALETTE[idx % len(DEFAULT_PALETTE)]

    chart_config = {
        "title": title,
        "subtitle": subtitle,
        "chartType": spec.get("chart_type", "doughnut"),
        "series": [{
            "dataSource": data_source,
            "xName": x_field,
            "yName": y_field,
            "pointColorMapping": "color",
            "innerRadius": "55%" if spec.get("chart_type") == "doughnut" else "0%",
        }],
        "tooltip": {"enable": True},
        "legendSettings": {"visible": True},
        "palette": DEFAULT_PALETTE,
    }

    return {
        "type": "chart",
        "title": title,
        "subtitle": subtitle,
        "chart_config": chart_config,
    }
