"""LangChain tool definitions for the Structure Specification RAG Agent.

Factory function returns 3 @tool functions that query the Structure Technical
Specifications from a Qdrant vector database.
"""

from __future__ import annotations

import logging

from langchain_core.tools import tool
from qdrant_client.models import Filter, FieldCondition, MatchValue

from backend.config import get_settings
from backend.rag.embeddings import get_single_embedding

logger = logging.getLogger(__name__)

COLLECTION_NAME = "ts_structure"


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


def create_ts_structure_tools(qdrant_client) -> list:
    """Create and return the 3 Structure Specification RAG tools."""

    settings = get_settings()

    @tool
    def search_structure_spec(query: str, top_k: int = 10) -> dict:
        """Search the Structure Technical Specification document using semantic search.

        Use this tool to find relevant specification requirements for structural
        works including formwork, reinforcing steel, concrete, concrete floor
        finishing, precast concrete, glass reinforced cement (GRC), and post
        tensioning works.

        Args:
            query: Natural language search query (e.g., "concrete mix design requirements",
                   "reinforcing steel specifications", "post tensioning procedures")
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
    def get_structure_spec_by_section(section_number: str) -> dict:
        """Retrieve all content for a specific structural specification section by number.

        Common section numbers:
        - 03100: Formwork of Concrete
        - 03210: Reinforcing Steel
        - 03300: Concrete (Cast-in-Place)
        - 03345: Concrete Floor Finishing
        - 03400: Precast Concrete, General
        - 03456: Glass Reinforced Cement (GRC)
        - 03600: Post Tensioning Works

        Args:
            section_number: The 5-digit section number (e.g., "03100", "03300")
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
    def get_structure_spec_by_division(division: str) -> dict:
        """Retrieve specification sections for the structural division.

        Use this tool to get all specs for:
        - Division 3: Concrete (formwork, reinforcing steel, concrete, precast, GRC, post tensioning)

        Args:
            division: The division number (e.g., "3")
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

    return [search_structure_spec, get_structure_spec_by_section, get_structure_spec_by_division]
