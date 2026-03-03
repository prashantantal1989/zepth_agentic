"""Formatting utilities — convert aggregated data into Syncfusion-ready structures."""

from __future__ import annotations

from typing import Any


def to_syncfusion_series(
    grouped_data: dict[str, int | float],
    x_name: str = "x",
    y_name: str = "y",
) -> list[dict[str, Any]]:
    """Convert a ``{label: value}`` dict into a Syncfusion dataSource array.

    Returns ``[{x_name: label, y_name: value}, ...]``.
    """
    return [{x_name: label, y_name: value} for label, value in grouped_data.items()]


def to_syncfusion_multi_series(
    series_data: dict[str, dict[str, int | float]],
    x_name: str = "x",
    y_name: str = "y",
) -> tuple[list[str], list[dict[str, Any]]]:
    """Convert nested grouped data into Syncfusion multi-series format.

    Input:  ``{series_name: {category: value, ...}, ...}``
    Output: ``(categories, [{name, dataSource: [{x, y}, ...]}, ...])``
    """
    # Collect all categories across all series
    all_categories: set[str] = set()
    for cats in series_data.values():
        all_categories.update(cats.keys())
    categories = sorted(all_categories)

    series_list = []
    for name, cat_values in series_data.items():
        data_source = [
            {x_name: cat, y_name: cat_values.get(cat, 0)}
            for cat in categories
        ]
        series_list.append({"name": name, "dataSource": data_source})

    return categories, series_list


def trend_to_syncfusion(
    trend_data: list[dict[str, Any]],
    x_field: str = "month",
    y_field: str = "value",
) -> list[dict[str, Any]]:
    """Convert trend_by_month output to Syncfusion dataSource.

    Returns ``[{x: "YYYY-MM", y: value}, ...]``.
    """
    return [{"x": item[x_field], "y": item[y_field]} for item in trend_data]
