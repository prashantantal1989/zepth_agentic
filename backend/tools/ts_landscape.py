"""LangChain tool definitions for the Landscape Specification RAG Agent.

Factory function returns 2 @tool functions that query the Landscape Technical
Specifications from a Qdrant vector database.
"""

from __future__ import annotations

import logging

from langchain_core.tools import tool
from qdrant_client.models import Filter, FieldCondition, MatchValue

from backend.config import get_settings
from backend.rag.embeddings import get_single_embedding

logger = logging.getLogger(__name__)

COLLECTION_NAME = "ts_landscape"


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
        for key in ("section_number", "section_title",
                     "part_number", "part_title",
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
        for key in ("section_number", "section_title",
                     "part_number", "part_title",
                     "subsection_number", "subsection_title"):
            if key in payload:
                entry[key] = payload[key]
        results.append(entry)
    results.sort(key=lambda x: x.get("chunk_index", 0))
    return results


def create_ts_landscape_tools(qdrant_client) -> list:
    """Create and return the 2 Landscape Specification RAG tools."""

    settings = get_settings()

    @tool
    def search_landscape_spec(query: str, top_k: int = 10) -> dict:
        """Search the Landscape Technical Specification document using semantic search.

        Use this tool to find relevant specification requirements for landscape
        works including pools, water features, exterior paving, landscape walls,
        site furnishings, metalworks, timberworks, irrigation, planting, and
        earthworks.

        Args:
            query: Natural language search query (e.g., "pool tile specifications",
                   "irrigation system requirements", "exterior paving materials")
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
    def get_landscape_spec_by_section(section_number: str) -> dict:
        """Retrieve all content for a specific landscape specification section by number.

        Common section numbers:
        - 131100: Pool & Water Feature Finishes
        - 321000: Exterior Paving
        - 323200: Landscape Walls
        - 323300: Structures, Site Furnishings & Play Equipment
        - 324000: Landscape Metalworks
        - 325000: Landscape Timberworks
        - 328000: Irrigation
        - 329000: Planting
        - 329113: Landscape Earthworks

        Args:
            section_number: The 6-digit section number (e.g., "131100", "329000")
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

    return [search_landscape_spec, get_landscape_spec_by_section]
