"""LangChain tool definitions for the Dubai Green Building Compliance Agent.

Factory function returns 4 @tool functions that query the Dubai Green Building
Regulations & Specifications from a Qdrant vector database.
"""

from __future__ import annotations

import logging
import re

from langchain_core.tools import tool
from qdrant_client.models import FieldCondition, Filter, MatchValue

from backend.config import get_settings
from backend.rag.embeddings import get_single_embedding

logger = logging.getLogger(__name__)

COLLECTION_NAME = "green_building"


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
        for key in (
            "section_number",
            "section_title",
            "chapter_number",
            "chapter_title",
            "regulation_number",
            "regulation_title",
            "hierarchy_path",
        ):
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
        for key in (
            "section_number",
            "section_title",
            "chapter_number",
            "chapter_title",
            "regulation_number",
            "regulation_title",
            "hierarchy_path",
        ):
            if key in payload:
                entry[key] = payload[key]
        results.append(entry)
    results.sort(key=lambda x: x.get("chunk_index", 0))
    return results


def create_green_building_tools(qdrant_client) -> list:
    """Create and return the 4 Green Building RAG tools bound to *qdrant_client*."""

    settings = get_settings()

    @tool
    def search_green_building(query: str, top_k: int = 10) -> dict:
        """Search the Dubai Green Building Regulations & Specifications using semantic search.

        Use this tool to find relevant regulations based on a natural language query.
        Returns the most relevant chunks with regulation numbers, section references,
        and page numbers.

        Args:
            query: Natural language search query
                   (e.g., "energy efficiency requirements for commercial buildings")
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
                "message": "No relevant regulations found. Try rephrasing your query.",
                "results": [],
            }

        return {
            "found": len(results),
            "results": _format_results(results),
        }

    @tool
    def get_regulation_by_number(regulation_number: str) -> dict:
        """Retrieve all content for a specific Green Building regulation by number.

        Use this tool when the user asks about a specific regulation by its number
        (e.g., "502.04", "304.03", "101.05"). Returns all chunks belonging to
        that regulation in reading order.

        Args:
            regulation_number: The regulation number in NNN.NN format
                               (e.g., "502.04", "304.03", "101.05")
        """
        regulation_number = (
            regulation_number.strip()
            .lstrip("Regulation").strip()
        )

        filter_condition = Filter(
            must=[
                FieldCondition(
                    key="regulation_number",
                    match=MatchValue(value=regulation_number),
                )
            ]
        )

        results, _ = qdrant_client.scroll(
            collection_name=COLLECTION_NAME,
            scroll_filter=filter_condition,
            limit=50,
        )

        if not results:
            # Fallback: semantic search for the regulation number
            query_vector = get_single_embedding(
                f"regulation {regulation_number}", settings.openai_api_key
            )
            response = qdrant_client.query_points(
                collection_name=COLLECTION_NAME,
                query=query_vector,
                limit=10,
                score_threshold=0.30,
            )
            fallback = response.points
            if not fallback:
                return {
                    "found": 0,
                    "message": (
                        f"No content found for regulation {regulation_number}. "
                        "Check the number format (e.g., '502.04') and try again."
                    ),
                    "results": [],
                }
            return {
                "found": len(fallback),
                "regulation_number": regulation_number,
                "note": "Exact match not found — showing semantically similar results.",
                "results": _format_results(fallback),
            }

        return {
            "found": len(results),
            "regulation_number": regulation_number,
            "results": _format_scroll_results(results),
        }

    @tool
    def get_section_overview(section: str) -> dict:
        """Retrieve an overview of a Dubai Green Building Regulations section.

        Use this tool when the user asks about an entire section or wants to
        understand the scope and requirements of a section.

        Sections available:
        - "100" or "Administration" — General, documentation, building typologies
        - "200" or "Definitions" — Defined terms and glossary
        - "300" or "Ecology" — Ecology & Planning requirements
        - "400" or "Vitality" — Building Vitality (health, comfort)
        - "500" or "Energy" — Resource Effectiveness: Energy
        - "600" or "Water" — Resource Effectiveness: Water
        - "700" or "Materials" — Materials & Waste

        Args:
            section: Section number or keyword (e.g., "500", "Energy", "Water")
        """
        section = section.strip()

        # Map keywords to section numbers
        _keyword_map = {
            "administration": "1", "general": "1",
            "definitions": "2",
            "ecology": "3", "planning": "3", "landscape": "3",
            "vitality": "4", "health": "4", "comfort": "4",
            "energy": "5", "500": "5",
            "water": "6", "600": "6",
            "materials": "7", "waste": "7", "700": "7",
            "100": "1", "200": "2", "300": "3", "400": "4",
        }
        section_key = _keyword_map.get(section.lower(), section)

        # Try exact section number filter
        filter_condition = Filter(
            must=[
                FieldCondition(
                    key="section_number",
                    match=MatchValue(value=section_key),
                )
            ]
        )
        results, _ = qdrant_client.scroll(
            collection_name=COLLECTION_NAME,
            scroll_filter=filter_condition,
            limit=60,
        )

        if results:
            formatted = _format_scroll_results(results)
            return {
                "found": len(formatted),
                "section": section,
                "overview_chunks": formatted[:12],
                "note": (
                    f"Showing first 12 of {len(formatted)} chunks for Section {section}. "
                    "Use get_regulation_by_number for specific regulation text."
                ),
            }

        # Fallback: semantic search
        query = f"Section {section} green building regulations requirements"
        query_vector = get_single_embedding(query, settings.openai_api_key)
        response = qdrant_client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_vector,
            limit=10,
            score_threshold=0.30,
        )
        fallback = response.points

        if not fallback:
            return {
                "found": 0,
                "message": f"No content found for section '{section}'.",
                "results": [],
            }

        return {
            "found": len(fallback),
            "section": section,
            "results": _format_results(fallback),
        }

    @tool
    def search_cross_references(regulation_number: str) -> dict:
        """Find regulations in the Green Building code that reference a given regulation.

        Use this tool to discover how a regulation connects to other parts of the code.

        Args:
            regulation_number: The regulation number to find references to
                               (e.g., "502.04", "304.03")
        """
        regulation_number = regulation_number.strip()

        query = (
            f"reference to regulation {regulation_number} "
            f"as per {regulation_number} see {regulation_number}"
        )
        query_vector = get_single_embedding(query, settings.openai_api_key)

        response = qdrant_client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_vector,
            limit=20,
            score_threshold=0.30,
        )
        results = response.points

        # Filter to chunks that actually mention the regulation number
        pattern = re.compile(
            rf"(?:Regulation|regulation|Reg\.?)?\s*{re.escape(regulation_number)}\b"
        )
        cross_refs = [r for r in results if pattern.search(r.payload.get("text", ""))]

        if not cross_refs:
            return {
                "found": 0,
                "target_regulation": regulation_number,
                "message": f"No cross-references to regulation {regulation_number} found.",
                "results": [],
            }

        return {
            "found": len(cross_refs),
            "target_regulation": regulation_number,
            "results": _format_results(cross_refs),
        }

    return [
        search_green_building,
        get_regulation_by_number,
        get_section_overview,
        search_cross_references,
    ]
