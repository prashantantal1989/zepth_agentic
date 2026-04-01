"""LangChain tool definitions for the Electrical Specification RAG Agent.

Factory function returns 3 @tool functions that query the Electrical
Specifications from a Qdrant vector database.
"""

from __future__ import annotations

import logging

from langchain_core.tools import tool
from qdrant_client.models import Filter, FieldCondition, MatchValue

from backend.config import get_settings
from backend.rag.embeddings import get_single_embedding

logger = logging.getLogger(__name__)

COLLECTION_NAME = "electrical_spec"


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


def create_electrical_spec_tools(qdrant_client) -> list:
    """Create and return the 3 Electrical Specification RAG tools."""

    settings = get_settings()

    @tool
    def search_electrical_spec(query: str, top_k: int = 10) -> dict:
        """Search the Electrical Specification document using semantic search.

        Use this tool to find relevant specification requirements for electrical
        systems including power distribution, switchboards, cables, grounding,
        generators, UPS, lighting, fire alarm, CCTV, access control, IBMS,
        home automation, and solar power systems.

        Args:
            query: Natural language search query (e.g., "diesel generator requirements",
                   "fire alarm system specifications", "cable tray sizing")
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
    def get_elec_spec_by_section(section_number: str) -> dict:
        """Retrieve all content for a specific electrical specification section by number.

        Common section numbers:
        - 250000: IBMS Specifications
        - 260000: Electrical General Requirements
        - 260010: Design Criteria and System Description
        - 260100: Testing and Commissioning
        - 260519: Wires and Cables
        - 260526: Grounding System
        - 260536: Cable Management, Trays, Trunking, Conduits
        - 262400: Low Voltage Switchboard & Components
        - 262419: Motor Control Centers
        - 262500: Low-Voltage Busways
        - 262726: Wiring Devices
        - 263213: Diesel Generator
        - 263353: UPS System
        - 264100: Lightning Protection System
        - 265000: Lighting System
        - 265200: Central Emergency Lighting System
        - 271000: SCS Specifications
        - 281300: Access Control System
        - 282300: VSS - IP CCTV Monitoring System
        - 283100: Fire Alarm and Voice Evacuation System
        - 480014: BIPV Solar Power Generation System

        Args:
            section_number: The 6-digit section number (e.g., "263213", "283100")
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
    def get_elec_spec_by_division(division: str) -> dict:
        """Retrieve specification sections for a specific electrical division.

        Use this tool to get all specs for a division:
        - Division 25: IBMS (Integrated Building Management System)
        - Division 26: Electrical
        - Division 27: Communications
        - Division 28: Security & Fire Alarm
        - Division 48: Communications (Solar)

        Args:
            division: The 2-digit division number (e.g., "25", "26", "27", "28", "48")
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

    return [search_electrical_spec, get_elec_spec_by_section, get_elec_spec_by_division]
