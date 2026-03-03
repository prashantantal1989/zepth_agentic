"""LangChain tool definitions for the OSH Code Compliance Agent.

Factory function returns 4 @tool functions that query the Occupational
Safety, Health and Working Conditions Code, 2020 from a Qdrant vector DB.

Schema stored per point:
  chapter_number  – "I", "II", ... "XIV"
  chapter_title   – "Preliminary", "Registration of Establishments", etc.
  part_number     – "I"–"VIII" (only for Chapter XI sectors)
  section_number  – "1", "25", "136" (string)
  section_title   – marginal note / heading text
  hierarchy_path  – "Chapter IV > Section 25"
"""

from __future__ import annotations

import logging
import re

from langchain_core.tools import tool
from qdrant_client.models import FieldCondition, Filter, MatchValue

from backend.config import get_settings
from backend.rag.embeddings import get_single_embedding

logger = logging.getLogger(__name__)

COLLECTION_NAME = "osh_code"

_CHAPTER_NAME_MAP = {
    "I":    "Preliminary",
    "II":   "Registration of Establishments",
    "III":  "Duties of Employers, Employees and Designers",
    "IV":   "Health, Safety and Working Conditions",
    "V":    "Welfare Provisions",
    "VI":   "Working Hours and Annual Leave with Wages",
    "VII":  "Employment of Women",
    "VIII": "Employment of Adolescents",
    "IX":   "Contract Labour",
    "X":    "Inter-State Migrant Workers",
    "XI":   "Special Provisions by Sector",
    "XII":  "Offences and Penalties",
    "XIII": "Social Security Fund",
    "XIV":  "Miscellaneous",
}

_CHAPTER_KEYWORD_MAP = {
    "preliminary": "I", "definitions": "I", "application": "I",
    "registration": "II", "register": "II",
    "duties": "III", "employer duties": "III", "designer": "III",
    "health": "IV", "safety": "IV", "working conditions": "IV",
    "factory": "IV", "mine": "IV", "plantation": "IV",
    "welfare": "V", "canteen": "V", "rest room": "V", "first aid": "V",
    "working hours": "VI", "overtime": "VI", "annual leave": "VI",
    "leave": "VI", "hours": "VI",
    "women": "VII", "maternity": "VII", "night shift": "VII",
    "adolescent": "VIII", "child": "VIII",
    "contract labour": "IX", "contractor": "IX",
    "migrant": "X", "inter-state": "X", "inter state": "X",
    "special provisions": "XI", "sector": "XI",
    "penalties": "XII", "offences": "XII", "fine": "XII",
    "social security": "XIII", "cess": "XIII", "fund": "XIII",
    "miscellaneous": "XIV", "inspector": "XIV", "rules": "XIV",
}


def _roman_to_int(roman: str) -> int:
    """Convert Roman numeral string to integer for sorting."""
    vals = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
    result, prev = 0, 0
    for ch in reversed(roman.upper()):
        val = vals.get(ch, 0)
        result += val if val >= prev else -val
        prev = val
    return result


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
            "chapter_number",
            "chapter_title",
            "part_number",
            "section_number",
            "section_title",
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
            "chapter_number",
            "chapter_title",
            "part_number",
            "section_number",
            "section_title",
            "hierarchy_path",
        ):
            if key in payload:
                entry[key] = payload[key]
        results.append(entry)
    results.sort(key=lambda x: x.get("chunk_index", 0))
    return results


def create_osh_code_tools(qdrant_client) -> list:
    """Create and return the 4 OSH Code RAG tools bound to *qdrant_client*."""

    settings = get_settings()

    @tool
    def search_osh_code(query: str, top_k: int = 10) -> dict:
        """Search the OSH Code 2020 using semantic search.

        Use this tool for general questions, topic searches, or when the user
        asks about a concept without a specific section number.

        Args:
            query: Natural language search query
                   (e.g., "annual leave entitlement for factory workers")
            top_k: Number of results to return (default 10, max 20)
        """
        print('//////////////////////////////////////////////////////////////////////////')
        print(f"Running search_osh_code with query={query!r} and top_k={top_k}")
        print('//////////////////////////////////////////////////////////////////////////')
        top_k = min(top_k, 20)
        query_vector = get_single_embedding(query, settings.openai_api_key)

        response = qdrant_client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_vector,
            limit=top_k,
            score_threshold=0.35,
        )
        results = response.points

        print("************************************************8")
        print(results)
        print("************************************************8")


        logger.info("Query: %s | Found: %d chunks | Scores: %s",
            query,
            len(results),
            [round(r.score, 4) for r in results],
        )
        for r in results:
            logger.info("  Chunk: page %d-%d | score=%.4f | %s...",
                r.payload.get("page_start"),
                r.payload.get("page_end"),
                r.score,
                r.payload.get("text", "")[:100],
            )

        if not results:
            return {
                "found": 0,
                "message": "No relevant sections found. Try rephrasing your query.",
                "results": [],
            }

        return {
            "found": len(results),
            "results":  (results),
        }

    @tool
    def get_section_by_number(section_number: str) -> dict:
        """Retrieve all content for a specific OSH Code section by its number.

        Use this tool when the user asks about a specific section by number.
        Section numbers are plain integers (e.g., "25", "136", "2").
        Sub-sections like "25(1)" — pass just "25" to retrieve the full section.

        Args:
            section_number: The section number as a string (e.g., "25", "136", "2")
        """
        # Strip common prefixes and sub-section notation
        section_number = (
            section_number.strip()
            .removeprefix("Section").removeprefix("section")
            .removeprefix("Sec.").removeprefix("Sec")
            .strip()
        )
        # Remove sub-section e.g. "25(1)" → "25"
        section_number = re.split(r"[(\[]", section_number)[0].strip()

        filter_condition = Filter(
            must=[
                FieldCondition(
                    key="section_number",
                    match=MatchValue(value=section_number),
                )
            ]
        )

        results, _ = qdrant_client.scroll(
            collection_name=COLLECTION_NAME,
            scroll_filter=filter_condition,
            limit=50,
        )

        if not results:
            # Fallback: semantic search
            query_vector = get_single_embedding(
                f"section {section_number} OSH Code 2020", settings.openai_api_key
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
                        f"No content found for Section {section_number}. "
                        "Check the number (1–136) and try again."
                    ),
                    "results": [],
                }
            return {
                "found": len(fallback),
                "section_number": section_number,
                "note": "Exact match not found — showing semantically similar results.",
                "results": _format_results(fallback),
            }

        return {
            "found": len(results),
            "section_number": section_number,
            "results": _format_scroll_results(results),
        }

    @tool
    def get_chapter_overview(chapter: str) -> dict:
        """Retrieve an overview of an OSH Code chapter — its sections and scope.

        Use this tool when the user asks about an entire chapter or wants to
        understand what a chapter covers.

        Chapters available:
        - "I"   or "Preliminary"        — Definitions, scope, application
        - "II"  or "Registration"        — Establishment registration
        - "III" or "Duties"              — Employer/employee duties
        - "IV"  or "Health Safety"       — HSW conditions, factories, mines
        - "V"   or "Welfare"             — Canteens, rest rooms, first aid
        - "VI"  or "Working Hours"       — Hours, overtime, annual leave
        - "VII" or "Women"               — Women employment provisions
        - "VIII" or "Adolescents"        — Young workers
        - "IX"  or "Contract Labour"     — Contract labour regulations
        - "X"   or "Migrant Workers"     — Inter-state migrant workers
        - "XI"  or "Special Provisions"  — Sector-specific: factories, mines, etc.
        - "XII" or "Penalties"           — Offences and penalties
        - "XIII" or "Social Security"    — Fund and cess provisions
        - "XIV" or "Miscellaneous"       — Inspector, rules, repeals

        Args:
            chapter: Chapter Roman numeral (e.g., "IV", "XI") or keyword
                     (e.g., "Welfare", "Penalties", "Working Hours")
        """
        chapter = chapter.strip()

        # Map keyword to Roman numeral
        chapter_roman = _CHAPTER_KEYWORD_MAP.get(chapter.lower(), chapter.upper())
        # Strip "Chapter " prefix
        m = re.match(r"^Chapter\s+([IVXLC]+)$", chapter, re.IGNORECASE)
        if m:
            chapter_roman = m.group(1).upper()

        if chapter_roman not in _CHAPTER_NAME_MAP:
            # Try numeric input: "4" → "IV"
            try:
                n = int(chapter_roman)
                roman_list = list(_CHAPTER_NAME_MAP.keys())
                chapter_roman = roman_list[n - 1] if 1 <= n <= len(roman_list) else None
            except ValueError:
                chapter_roman = None

        if not chapter_roman or chapter_roman not in _CHAPTER_NAME_MAP:
            return {
                "found": 0,
                "message": (
                    f"Unknown chapter '{chapter}'. "
                    "Use Roman numeral (I–XIV) or keyword like 'Welfare', 'Penalties'."
                ),
                "results": [],
            }

        chapter_name = _CHAPTER_NAME_MAP[chapter_roman]

        filter_condition = Filter(
            must=[
                FieldCondition(
                    key="chapter_number",
                    match=MatchValue(value=chapter_roman),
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
                "chapter_number": chapter_roman,
                "chapter_name": chapter_name,
                "overview_chunks": formatted[:12],
                "note": (
                    f"Showing first 12 of {len(formatted)} chunks for "
                    f"Chapter {chapter_roman} ({chapter_name}). "
                    "Use get_section_by_number for specific section content."
                ),
            }

        # Fallback: semantic search
        query_vector = get_single_embedding(
            f"Chapter {chapter_roman} {chapter_name} OSH Code 2020",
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
                "message": f"No content found for Chapter {chapter_roman} ({chapter_name}).",
                "results": [],
            }

        return {
            "found": len(fallback),
            "chapter_number": chapter_roman,
            "chapter_name": chapter_name,
            "results": _format_results(fallback),
        }

    @tool
    def search_cross_references(section_number: str) -> dict:
        """Find sections in the OSH Code that reference a given section.

        Use this tool to discover how a section connects to other parts of
        the Code. Searches for mentions of the section number in other chunks.

        Args:
            section_number: The section number to find references to
                            (e.g., "25", "2", "136")
        """
        section_number = re.split(r"[(\[]", section_number.strip())[0].strip()
        section_number = (
            section_number
            .removeprefix("Section").removeprefix("section")
            .removeprefix("Sec.").strip()
        )

        query = (
            f"reference to section {section_number} "
            f"as per section {section_number} "
            f"under section {section_number} "
            f"referred to in section {section_number}"
        )
        query_vector = get_single_embedding(query, settings.openai_api_key)

        response = qdrant_client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_vector,
            limit=20,
            score_threshold=0.30,
        )
        results = response.points

        # Filter to chunks that actually mention the section number
        pattern = re.compile(
            rf"(?:section|Section|Sec\.?)\s*{re.escape(section_number)}\b"
        )
        cross_refs = [r for r in results if pattern.search(r.payload.get("text", ""))]

        if not cross_refs:
            return {
                "found": 0,
                "target_section": section_number,
                "message": f"No cross-references to Section {section_number} found.",
                "results": [],
            }

        return {
            "found": len(cross_refs),
            "target_section": section_number,
            "results": _format_results(cross_refs),
        }

    return [
        search_osh_code,
        get_section_by_number,
        get_chapter_overview,
        search_cross_references,
    ]
