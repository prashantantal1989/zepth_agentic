"""LangChain tool definitions for the FIDIC Contract RAG Agent.

Factory function returns 3 @tool functions that query FIDIC General Conditions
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

COLLECTION_NAME = "fidic_general_conditions"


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
        # Include clause metadata if present
        for key in ("clause_number", "clause_title", "sub_clause_number",
                     "sub_clause_title", "hierarchy_path"):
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
        for key in ("clause_number", "clause_title", "sub_clause_number",
                     "sub_clause_title", "hierarchy_path"):
            if key in payload:
                entry[key] = payload[key]
        results.append(entry)
    # Sort by chunk_index for reading order
    results.sort(key=lambda x: x.get("chunk_index", 0))
    return results


def create_fidic_tools(qdrant_client) -> list:
    """Create and return the 3 FIDIC RAG tools bound to *qdrant_client*."""

    settings = get_settings()

    @tool
    def search_fidic_contract(query: str, top_k: int = 10) -> dict:
        """Search the FIDIC General Conditions of Contract using semantic search.

        Use this tool to find relevant contract clauses and provisions based on
        a natural language query. Returns the most relevant chunks with clause
        metadata and page references.

        Args:
            query: Natural language search query (e.g., "contractor insurance obligations")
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
        """Retrieve all content for a specific FIDIC clause or sub-clause by number.

        Use this tool when the user asks about a specific clause (e.g., "Clause 8"
        or "Sub-Clause 4.2" or "13.2.1"). Returns all chunks belonging to that
        clause in reading order.

        Args:
            clause_number: The clause or sub-clause number (e.g., "8", "4.2", "13.2.1")
        """
        clause_number = clause_number.strip().lstrip("Clause").lstrip("Sub-Clause").strip()

        # Determine which field to filter on based on the format
        parts = clause_number.split(".")
        if len(parts) == 1:
            # Main clause (e.g., "8")
            filter_condition = Filter(
                must=[
                    FieldCondition(key="clause_number", match=MatchValue(value=clause_number))
                ]
            )
        else:
            # Sub-clause (e.g., "4.2" or "13.2.1")
            filter_condition = Filter(
                must=[
                    FieldCondition(key="sub_clause_number", match=MatchValue(value=clause_number))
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
                "message": f"No content found for clause {clause_number}. "
                           "Check the clause number and try again.",
                "results": [],
            }

        return {
            "found": len(results),
            "clause_number": clause_number,
            "results": _format_scroll_results(results),
        }

    @tool
    def search_cross_references(clause_number: str) -> dict:
        """Find clauses that reference a given FIDIC clause or sub-clause.

        Use this tool to discover how a clause connects to other parts of the
        contract. Searches for mentions of the clause number in other chunks.

        Args:
            clause_number: The clause or sub-clause number to find references to
                          (e.g., "8.1", "13", "4.2")
        """
        clause_number = clause_number.strip()

        # Build a semantic query to find references
        query = f"reference to clause {clause_number} sub-clause {clause_number}"
        query_vector = get_single_embedding(query, settings.openai_api_key)

        response = qdrant_client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_vector,
            limit=20,
            score_threshold=0.30,
        )
        results = response.points

        # Filter to only chunks that actually mention the clause number in their text
        pattern = re.compile(
            rf"(?:Sub-Clause|Clause|sub-clause|clause)?\s*{re.escape(clause_number)}\b"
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

    return [search_fidic_contract, get_clause_by_number, search_cross_references]
