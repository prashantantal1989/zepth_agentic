"""Build table configurations for analysis report sections."""

from __future__ import annotations

from typing import Any


def build_table_section(
    spec: dict,
    datasets: dict,
) -> dict[str, Any]:
    """Build a table section from an analysis spec.

    Parameters
    ----------
    spec : dict
        Expected keys:
        - data_source: str (key into *datasets*)
        - title: str
        - columns: list[dict] — each has {field, headerText, width?, type?}
        - sort_field: str (optional)
        - sort_order: str (optional, "asc" or "desc")
        - max_rows: int (optional, default 50)
    datasets : dict
        Keyed by data_source name.
    """
    data_key = spec.get("data_source", "")
    title = spec.get("title", "Table")
    subtitle = spec.get("subtitle", "")
    raw = datasets.get(data_key, [])

    if not isinstance(raw, list):
        raw = []

    # Column definitions
    columns = spec.get("columns", [])
    if not columns and raw:
        # Auto-generate columns from first record
        columns = [
            {"field": k, "headerText": k.replace("_", " ").title(), "type": _infer_type(v)}
            for k, v in raw[0].items()
        ]

    # Sort if requested
    sort_field = spec.get("sort_field")
    sort_order = spec.get("sort_order", "desc")
    if sort_field and raw:
        raw = sorted(
            raw,
            key=lambda x: x.get(sort_field, 0) if isinstance(x.get(sort_field, 0), (int, float)) else 0,
            reverse=(sort_order == "desc"),
        )

    # Limit rows
    max_rows = spec.get("max_rows", 50)
    data_source = raw[:max_rows]

    table_config = {
        "columns": columns,
        "dataSource": data_source,
        "allowSorting": True,
        "allowFiltering": False,
        "totalRecords": len(raw),
        "displayedRecords": len(data_source),
    }

    return {
        "type": "table",
        "title": title,
        "subtitle": subtitle,
        "table_config": table_config,
    }


def _infer_type(value: Any) -> str:
    """Infer a simple column type from a sample value."""
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "number"
    if isinstance(value, float):
        return "number"
    return "string"
