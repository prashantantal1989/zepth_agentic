"""LangChain tool definitions for the Mechanical Specification RAG Agent.

Factory function returns 3 @tool functions that query the Mechanical Specification
from a Qdrant vector database.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from langchain_core.tools import tool
from qdrant_client.models import Filter, FieldCondition, MatchValue

from backend.config import get_settings
from backend.rag.embeddings import get_single_embedding

logger = logging.getLogger(__name__)

COLLECTION_NAME = "mechanical_spec"


def _format_results(scored_points: list) -> list[dict]:
    """Convert Qdrant ScoredPoint objects to clean dicts for the LLM."""
    results = []
    for point in scored_points:
        payload = point.payload
        entry = {
            "text": payload.get("text", ""),
            "page_start": payload.get("page_start"),
            "page_end": payload.get("page_end"),
            "score": round(point.score, 4) if hasattr(point, "score") else None,
        }
        for key in ("section_number", "section_title", "division",
                     "division_name", "part_number", "part_title",
                     "subsection_number", "subsection_title"):
            if key in payload:
                entry[key] = payload[key]
        results.append(entry)
    return results


def _format_scroll_results(points: list) -> list[dict]:
    """Convert Qdrant scroll Record objects to clean dicts for the LLM."""
    results = []
    for point in points:
        payload = point.payload
        entry = {
            "text": payload.get("text", ""),
            "page_start": payload.get("page_start"),
            "page_end": payload.get("page_end"),
            "chunk_index": payload.get("chunk_index"),
        }
        for key in ("section_number", "section_title", "division",
                     "division_name", "part_number", "part_title",
                     "subsection_number", "subsection_title"):
            if key in payload:
                entry[key] = payload[key]
        results.append(entry)
    results.sort(key=lambda x: x.get("chunk_index", 0))
    return results


def create_mechanical_spec_tools(qdrant_client) -> list:
    """Create and return the 3 Mechanical Specification RAG tools."""

    settings = get_settings()

    @tool
    def search_mechanical_spec(query: str, top_k: int = 10) -> dict:
        """Search the Mechanical Specification document using semantic search.

        Use this tool to find relevant specification requirements for mechanical
        systems including HVAC, plumbing, fire fighting, LPG, piping, pumps,
        duct works, sprinklers, and other MEP systems.

        Args:
            query: Natural language search query (e.g., "LPG gas system requirements",
                   "fire sprinkler pipe specifications", "HVAC duct insulation")
            top_k: Number of results to return (default 10, max 20)
        """
        top_k = min(top_k, 20)
        query_vector = get_single_embedding(query, settings.openai_api_key)

        response = qdrant_client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_vector,
            limit=top_k,
            score_threshold=0.35,
        )
        results = response.points

        if not results:
            return {
                "found": 0,
                "message": "No relevant specification sections found. Try rephrasing your query.",
                "results": [],
            }

        return {
            "found": len(results),
            "results": _format_results(results),
        }

    @tool
    def get_spec_by_section(section_number: str) -> dict:
        """Retrieve all content for a specific mechanical specification section by number.

        Use this tool when the user asks about a specific section (e.g., "Section 231126"
        for LPG, "Section 211300" for sprinklers, "Section 233113" for duct works).

        Common section numbers:
        - 230000: Mechanical General Requirements
        - 211300: Fire Suppression Sprinkler Systems
        - 212200: Clean Agent Gas Extinguishing System
        - 221116: Plumbing Piping
        - 231126: Facility Liquefied Petroleum Gas (LPG)
        - 233113: Duct Works
        - 237433: Air Handling Units
        - 238126: Air Conditioning System

        Args:
            section_number: The 6-digit section number (e.g., "231126", "211300")
        """
        section_number = section_number.strip().replace(" ", "")

        filter_condition = Filter(
            must=[
                FieldCondition(key="section_number", match=MatchValue(value=section_number))
            ]
        )

        results, _next_offset = qdrant_client.scroll(
            collection_name=COLLECTION_NAME,
            scroll_filter=filter_condition,
            limit=100,
        )

        if not results:
            return {
                "found": 0,
                "message": f"No content found for section {section_number}. "
                           "Check the section number and try again.",
                "results": [],
            }

        return {
            "found": len(results),
            "section_number": section_number,
            "results": _format_scroll_results(results),
        }

    @tool
    def get_spec_by_division(division: str) -> dict:
        """Retrieve specification sections for a specific division.

        Use this tool to get all specs for a division:
        - Division 21: Fire Fighting
        - Division 22: Plumbing
        - Division 23: HVAC & General Mechanical

        Args:
            division: The 2-digit division number (e.g., "21", "22", "23")
        """
        division = division.strip()

        filter_condition = Filter(
            must=[
                FieldCondition(key="division", match=MatchValue(value=division))
            ]
        )

        results, _next_offset = qdrant_client.scroll(
            collection_name=COLLECTION_NAME,
            scroll_filter=filter_condition,
            limit=50,
        )

        if not results:
            return {
                "found": 0,
                "message": f"No content found for Division {division}.",
                "results": [],
            }

        return {
            "found": len(results),
            "division": division,
            "results": _format_scroll_results(results),
        }

    return [search_mechanical_spec, get_spec_by_section, get_spec_by_division]
