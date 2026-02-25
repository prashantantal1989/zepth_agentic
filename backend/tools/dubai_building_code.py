"""LangChain tool definitions for the Dubai Building Code Compliance Agent.

Factory function returns 4 @tool functions that query the Dubai Building Code 2021
from a Qdrant vector database.

Schema stored per point:
  part_letter   – "A" … "K"
  part_name     – "General", "Architecture", etc.
  clause_number – "A.2.1", "B.4.3", etc.
  clause_title  – heading text (when detected)
  hierarchy_path – "Part A (General) > A.2.1"
"""

from __future__ import annotations

import logging
import re

from langchain_core.tools import tool
from qdrant_client.models import FieldCondition, Filter, MatchValue

from backend.config import get_settings
from backend.rag.embeddings import get_single_embedding

logger = logging.getLogger(__name__)

COLLECTION_NAME = "dubai_building_code"

_PART_NAME_MAP = {
    "A": "General",
    "B": "Architecture",
    "C": "Accessibility",
    "D": "Vertical Transportation",
    "E": "Building Envelope",
    "F": "Structure",
    "G": "Incoming Utilities",
    "H": "Indoor Environment",
    "J": "Security",
    "K": "Villas",
}

# Keyword → Part letter for get_part_overview
_PART_KEYWORD_MAP = {
    "general": "A",
    "architecture": "B",
    "accessibility": "C",
    "vertical": "D", "transportation": "D", "lift": "D", "elevator": "D",
    "envelope": "E", "building envelope": "E",
    "structure": "F", "structural": "F",
    "utilities": "G", "incoming": "G", "mep": "G",
    "indoor": "H", "environment": "H", "indoor environment": "H",
    "security": "J",
    "villas": "K", "villa": "K",
}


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
            "part_letter",
            "part_name",
            "clause_number",
            "clause_title",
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
            "part_letter",
            "part_name",
            "clause_number",
            "clause_title",
            "hierarchy_path",
        ):
            if key in payload:
                entry[key] = payload[key]
        results.append(entry)
    results.sort(key=lambda x: x.get("chunk_index", 0))
    return results


def create_dubai_building_code_tools(qdrant_client) -> list:
    """Create and return the 4 Dubai Building Code RAG tools bound to *qdrant_client*."""

    settings = get_settings()

    @tool
    def search_dubai_building_code(query: str, top_k: int = 10) -> dict:
        """Search the Dubai Building Code 2021 using semantic search.

        Use this tool to find relevant code clauses and provisions based on
        a natural language query. Returns the most relevant chunks with Part
        letter, clause number, and page references.

        Args:
            query: Natural language search query
                   (e.g., "fire resistance requirements for high-rise buildings")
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
                "message": "No relevant clauses found. Try rephrasing your query.",
                "results": [],
            }

        return {
            "found": len(results),
            "results": _format_results(results),
        }

    @tool
    def get_clause_by_number(clause_number: str) -> dict:
        """Retrieve all content for a specific Dubai Building Code clause by number.

        Use this tool when the user asks about a specific clause by its number.
        The DBC uses Letter.Number notation — e.g. "A.2.1", "B.4.3", "F.6".
        For a whole Part, use get_part_overview instead.

        Args:
            clause_number: The clause number in Letter.Number format
                           (e.g., "A.2.1", "B.4.3", "H.2", "F.6.1.2")
        """
        # Normalise — strip common prefixes
        clause_number = (
            clause_number.strip()
            .removeprefix("Clause").removeprefix("clause")
            .removeprefix("Section").removeprefix("section")
            .strip()
        )

        filter_condition = Filter(
            must=[
                FieldCondition(
                    key="clause_number",
                    match=MatchValue(value=clause_number),
                )
            ]
        )

        results, _ = qdrant_client.scroll(
            collection_name=COLLECTION_NAME,
            scroll_filter=filter_condition,
            limit=100,
        )

        if not results:
            # Fallback: semantic search
            query_vector = get_single_embedding(
                f"clause {clause_number} Dubai Building Code", settings.openai_api_key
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
                        f"No content found for clause {clause_number}. "
                        "Check the number format (e.g., 'B.4.3') and try again."
                    ),
                    "results": [],
                }
            return {
                "found": len(fallback),
                "clause_number": clause_number,
                "note": "Exact match not found — showing semantically similar results.",
                "results": _format_results(fallback),
            }

        return {
            "found": len(results),
            "clause_number": clause_number,
            "results": _format_scroll_results(results),
        }

    @tool
    def get_part_overview(part: str) -> dict:
        """Retrieve an overview of a Dubai Building Code Part — its clauses and scope.

        Use this tool when the user asks about the scope, structure, or requirements
        of an entire Part (e.g., "What does Part B cover?" or "Overview of Structure").

        Parts available:
        - "A" or "General"        — Administration, definitions, scope
        - "B" or "Architecture"   — Spatial requirements, circulation, access
        - "C" or "Accessibility"  — Universal design, accessible routes
        - "D" or "Vertical Transportation" — Lifts, escalators, conveyors
        - "E" or "Building Envelope" — Facades, roofs, insulation, glazing
        - "F" or "Structure"      — Structural design, loads, foundations
        - "G" or "Incoming Utilities" — Electrical, plumbing, telecoms
        - "H" or "Indoor Environment" — Lighting, ventilation, acoustics
        - "J" or "Security"       — CCTV, access control, intrusion detection
        - "K" or "Villas"         — Special requirements for villa typologies

        Args:
            part: Part letter (e.g., "A", "B") or keyword (e.g., "Structure", "Villas")
        """
        part = part.strip()

        # Map keyword to letter
        part_letter = _PART_KEYWORD_MAP.get(part.lower(), part.upper())
        # Keep only the letter if input was e.g. "Part A"
        m = re.match(r"^Part\s+([A-K])$", part, re.IGNORECASE)
        if m:
            part_letter = m.group(1).upper()

        # Ensure it's a single valid letter
        if part_letter not in _PART_NAME_MAP:
            part_letter = part.upper()[:1] if part.upper()[:1] in _PART_NAME_MAP else None

        if not part_letter:
            return {
                "found": 0,
                "message": (
                    f"Unknown Part '{part}'. "
                    "Use a letter (A-K) or keyword like 'Structure', 'Architecture'."
                ),
                "results": [],
            }

        part_name = _PART_NAME_MAP[part_letter]

        filter_condition = Filter(
            must=[
                FieldCondition(
                    key="part_letter",
                    match=MatchValue(value=part_letter),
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
                "part_letter": part_letter,
                "part_name": part_name,
                "overview_chunks": formatted[:12],
                "note": (
                    f"Showing first 12 of {len(formatted)} chunks for "
                    f"Part {part_letter} ({part_name}). "
                    "Use get_clause_by_number for specific clause content."
                ),
            }

        # Fallback: semantic search
        query_vector = get_single_embedding(
            f"Part {part_letter} {part_name} Dubai Building Code overview",
            settings.openai_api_key,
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
                "message": f"No content found for Part {part_letter} ({part_name}).",
                "results": [],
            }

        return {
            "found": len(fallback),
            "part_letter": part_letter,
            "part_name": part_name,
            "results": _format_results(fallback),
        }

    @tool
    def search_cross_references(clause_number: str) -> dict:
        """Find clauses in the Dubai Building Code that reference a given clause.

        Use this tool to discover how a clause connects to other parts of the code.

        Args:
            clause_number: The clause number to find references to
                           (e.g., "B.4.3", "A.2.1", "F.6")
        """
        clause_number = clause_number.strip()

        query = (
            f"reference to clause {clause_number} "
            f"as per {clause_number} see {clause_number} "
            f"in accordance with {clause_number}"
        )
        query_vector = get_single_embedding(query, settings.openai_api_key)

        response = qdrant_client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_vector,
            limit=20,
            score_threshold=0.30,
        )
        results = response.points

        # Filter to chunks that actually mention the clause number
        pattern = re.compile(
            rf"(?:Clause|clause|Section|section)?\s*{re.escape(clause_number)}\b"
        )
        cross_refs = [r for r in results if pattern.search(r.payload.get("text", ""))]

        if not cross_refs:
            return {
                "found": 0,
                "target_clause": clause_number,
                "message": f"No cross-references to clause {clause_number} found.",
                "results": [],
            }

        return {
            "found": len(cross_refs),
            "target_clause": clause_number,
            "results": _format_results(cross_refs),
        }

    return [
        search_dubai_building_code,
        get_clause_by_number,
        get_part_overview,
        search_cross_references,
    ]
