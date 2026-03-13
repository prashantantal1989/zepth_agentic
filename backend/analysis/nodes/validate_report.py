"""validate_report node — schema validation for the assembled report."""

from __future__ import annotations

import logging

from backend.analysis.state import AnalysisState

logger = logging.getLogger(__name__)


async def validate_report(state: AnalysisState) -> dict:
    """Validate the report_payload for completeness and correctness.

    Returns validation_errors list (empty = valid).
    """
    payload = state.get("report_payload")
    errors: list[str] = []

    if not payload:
        errors.append("report_payload is missing")
        return {"validation_errors": errors, "retry_count": state.get("retry_count", 0) + 1}

    # Metadata checks
    metadata = payload.get("metadata", {})
    if not metadata.get("title"):
        errors.append("Report metadata missing 'title'")
    if not metadata.get("generated_at"):
        errors.append("Report metadata missing 'generated_at'")

    # Sections checks
    sections = payload.get("sections", [])
    if not sections:
        errors.append("Report has no sections")

    for idx, section in enumerate(sections):
        section_type = section.get("type", "")
        section_title = section.get("title", f"Section {idx}")

        if section.get("error"):
            errors.append(f"Section '{section_title}' has build error: {section['error']}")
            continue

        if section_type == "chart":
            _validate_chart(section, section_title, errors)
        elif section_type == "table":
            _validate_table(section, section_title, errors)
        elif section_type == "insight":
            _validate_insight(section, section_title, errors)
        elif section_type == "kpi_card":
            _validate_kpi(section, section_title, errors)

    # Summary check
    if not payload.get("summary"):
        errors.append("Report missing summary text")

    if errors:
        logger.warning("Report validation errors: %s", errors)

    return {
        "validation_errors": errors,
        "retry_count": state.get("retry_count", 0) + 1,
    }


def _validate_chart(section: dict, title: str, errors: list[str]) -> None:
    config = section.get("chart_config", {})
    if not config:
        errors.append(f"Chart '{title}' missing chart_config")
        return
    series = config.get("series", [])
    if not series:
        errors.append(f"Chart '{title}' has no series")
        return
    for i, s in enumerate(series):
        ds = s.get("dataSource", [])
        if not ds:
            errors.append(f"Chart '{title}' series[{i}] has empty dataSource")


def _validate_table(section: dict, title: str, errors: list[str]) -> None:
    config = section.get("table_config", {})
    if not config:
        errors.append(f"Table '{title}' missing table_config")
        return
    columns = config.get("columns", [])
    data_source = config.get("dataSource", [])
    if not columns:
        errors.append(f"Table '{title}' has no column definitions")
    if not data_source:
        errors.append(f"Table '{title}' has empty dataSource")
    # Check column fields exist in data
    if columns and data_source:
        data_fields = set(data_source[0].keys()) if data_source else set()
        for col in columns:
            if col.get("field") and col["field"] not in data_fields:
                errors.append(
                    f"Table '{title}' column '{col['field']}' not found in data"
                )


def _validate_insight(section: dict, title: str, errors: list[str]) -> None:
    if not section.get("narrative"):
        errors.append(f"Insight '{title}' has empty narrative")


def _validate_kpi(section: dict, title: str, errors: list[str]) -> None:
    cards = section.get("cards", [])
    if not cards:
        errors.append(f"KPI section '{title}' has no cards")
        return
    zero_count = sum(1 for c in cards if c.get("rawValue") in (0, None, ""))
    if zero_count == len(cards):
        errors.append(
            f"KPI section '{title}' has all zero/empty values — likely a data_source mismatch"
        )
