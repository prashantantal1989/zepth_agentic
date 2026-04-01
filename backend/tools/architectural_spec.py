"""LangChain tool definitions for the Architectural Specification RAG Agent.

Factory function returns 3 @tool functions that query the Architectural & ID
Specifications from a Qdrant vector database.
"""

from __future__ import annotations

import logging

from langchain_core.tools import tool
from qdrant_client.models import Filter, FieldCondition, MatchValue

from backend.config import get_settings
from backend.rag.embeddings import get_single_embedding

logger = logging.getLogger(__name__)

COLLECTION_NAME = "architectural_spec"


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


def create_architectural_spec_tools(qdrant_client) -> list:
    """Create and return the 3 Architectural Specification RAG tools."""

    settings = get_settings()

    @tool
    def search_architectural_spec(query: str, top_k: int = 10) -> dict:
        """Search the Architectural & ID Specification document using semantic search.

        Use this tool to find relevant specification requirements for architectural
        works including concrete, masonry, metals, wood, waterproofing, doors,
        windows, glazing, finishes, tiling, painting, flooring, elevators, and
        general construction requirements.

        Args:
            query: Natural language search query (e.g., "aluminum window specifications",
                   "ceramic tile requirements", "waterproofing membrane")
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
    def get_arch_spec_by_section(section_number: str) -> dict:
        """Retrieve all content for a specific architectural specification section by number.

        Common section numbers:
        - 011100: Summary of Works
        - 013300: Submittal Procedures
        - 033500: Concrete Finishing
        - 042226: Autoclaved Aerated Concrete Unit Masonry
        - 055013: Hand Railings
        - 071400: Fluid Applied Waterproofing
        - 072100: Building Insulation
        - 081113: Hollow Metal Doors & Frames
        - 085113: Aluminum Windows
        - 088000: Glazing
        - 093000: Tiling
        - 095200: Gypsum Board Suspended Ceiling
        - 099100: Painting
        - 142000: Electric Elevators

        Args:
            section_number: The 6-digit section number (e.g., "085113", "093000")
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
    def get_arch_spec_by_division(division: str) -> dict:
        """Retrieve specification sections for a specific architectural division.

        Use this tool to get all specs for a division:
        - Division 01: General Requirements
        - Division 02: Existing Conditions
        - Division 03: Concrete
        - Division 04: Masonry
        - Division 05: Metals
        - Division 06: Wood, Plastics & Composites
        - Division 07: Thermal & Moisture Protection
        - Division 08: Openings
        - Division 09: Finishes
        - Division 10: Specialties
        - Division 11: Equipment
        - Division 14: Conveying Equipment

        Args:
            division: The 2-digit division number (e.g., "01", "08", "09")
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

    return [search_architectural_spec, get_arch_spec_by_section, get_arch_spec_by_division]
