"""gather_data node — transforms raw_data into processed_datasets."""

from __future__ import annotations

import logging
from typing import Any

from backend.analysis.state import AnalysisState
from backend.analysis.transforms.aggregators import (
    count_by,
    group_by,
    percentage_breakdown,
    summary,
    top_n,
    trend_by_month,
)

logger = logging.getLogger(__name__)

# Map operation names to transform functions
OPERATIONS = {
    "count_by": count_by,
    "group_by": group_by,
    "trend_by_month": trend_by_month,
    "top_n": top_n,
    "percentage_breakdown": percentage_breakdown,
    "summary": summary,
}


async def gather_data(state: AnalysisState) -> dict:
    """Execute data_transforms from the analysis plan to produce processed_datasets."""
    plan = state.get("analysis_plan")
    raw_data = state.get("raw_data", {})

    if not plan:
        return {"processed_datasets": {}, "validation_errors": ["No analysis plan available"]}

    transforms = plan.get("data_transforms", [])
    datasets: dict[str, Any] = {}

    for transform in transforms:
        output_key = transform.get("output_key", "")
        source_path = transform.get("source_path", "")
        operation = transform.get("operation", "passthrough")
        params = transform.get("params", {})

        try:
            # Resolve source data from raw_data using dot-notation path
            source_data = _resolve_path(raw_data, source_path)

            if source_data is None:
                logger.warning("Source path %r not found in raw_data", source_path)
                datasets[output_key] = []
                continue

            if operation == "passthrough":
                datasets[output_key] = source_data
            elif operation in OPERATIONS:
                fn = OPERATIONS[operation]
                if operation == "trend_by_month":
                    datasets[output_key] = fn(
                        source_data,
                        date_field=params.get("date_field", params.get("key", "")),
                        value_field=params.get("value_field"),
                    )
                elif operation == "top_n":
                    datasets[output_key] = fn(
                        source_data,
                        sort_key=params.get("sort_key", params.get("key", "")),
                        n=params.get("n", 10),
                    )
                elif operation == "summary":
                    datasets[output_key] = fn(
                        source_data,
                        key=params.get("key", ""),
                        value_field=params.get("value_field"),
                    )
                else:
                    # count_by, group_by, percentage_breakdown all take (data, key)
                    datasets[output_key] = fn(source_data, key=params.get("key", ""))
            else:
                logger.warning("Unknown operation: %s", operation)
                datasets[output_key] = source_data

        except Exception as exc:
            logger.warning("Transform %r failed: %s", output_key, exc)
            datasets[output_key] = []

    return {"processed_datasets": datasets}


def _resolve_path(data: dict, path: str) -> Any:
    """Resolve a dot-notation path into a nested dict.

    ``_resolve_path({"a": {"b": [1,2]}}, "a.b")`` returns ``[1, 2]``.
    An empty path returns the entire *data* dict.
    """
    if not path:
        return data

    parts = path.split(".")
    current = data
    for part in parts:
        if isinstance(current, dict):
            current = current.get(part)
        elif isinstance(current, list) and part.isdigit():
            idx = int(part)
            current = current[idx] if idx < len(current) else None
        else:
            return None
        if current is None:
            return None
    return current
