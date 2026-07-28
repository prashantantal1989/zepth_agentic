"""LangChain tool definitions for the Submittal Review Agent.

Hybrid agent that combines:
- File extraction loading (from cached upload results)
- Multi-discipline Specification RAG search (from Qdrant)
  Covers: Mechanical, Architectural, Electrical, Structural, Landscape
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.tools import tool
from qdrant_client.models import Filter, FieldCondition, MatchValue

from backend.config import get_settings
from backend.rag.embeddings import get_single_embedding
from backend.services.drawing_processor import (
    build_review_context,
    load_processing_result,
)

logger = logging.getLogger(__name__)

MECHANICAL_SPEC_COLLECTION = "mechanical_spec"
ARCHITECTURAL_SPEC_COLLECTION = "architectural_spec"
ELECTRICAL_SPEC_COLLECTION = "electrical_spec"
STRUCTURE_SPEC_COLLECTION = "ts_structure"
LANDSCAPE_SPEC_COLLECTION = "ts_landscape"


def _format_spec_results(scored_points: list) -> list[dict]:
    """Convert Qdrant ScoredPoint objects to clean dicts."""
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
    """Convert Qdrant scroll Record objects to clean dicts."""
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
                     "division_name", "part_number", "part_title"):
            if key in payload:
                entry[key] = payload[key]
        results.append(entry)
    results.sort(key=lambda x: x.get("chunk_index", 0))
    return results


def create_submittal_review_tools(qdrant_client: Any, llm: Any = None, selected_rag_agents: list[str] | None = None) -> list:
    """Create tools for the Submittal Review Agent.

    Combines upload extraction loading with multi-discipline spec RAG search
    across: Mechanical, Architectural, Electrical, Structural, and Landscape
    Qdrant collections.

    If *selected_rag_agents* is provided, only tools for the selected spec
    agents are included. Otherwise all spec tools are returned.
    """

    settings = get_settings()

    @tool
    def get_drawing_extraction(upload_id: str) -> dict:
        """Load the extracted content from an uploaded drawing/document.

        ALWAYS call this tool first when reviewing an uploaded document.
        Returns the full extraction including text, tables, and vision analysis
        formatted as readable context.

        Args:
            upload_id: The upload ID returned from the file upload endpoint
        """
        result = load_processing_result(upload_id)
        if not result:
            return {
                "error": f"No processing result found for upload_id: {upload_id}. "
                         "The file may still be processing or the upload_id is invalid.",
            }

        if result.get("status") == "failed":
            return {
                "error": f"Processing failed for this upload: {result.get('error', 'Unknown error')}",
            }

        # Build formatted context from extraction results
        context = build_review_context(result)

        return {
            "upload_id": upload_id,
            "filename": result.get("filename"),
            "page_count": result.get("page_count"),
            "processing_time_ms": result.get("processing_time_ms"),
            "extraction_context": context,
        }

    @tool
    def search_mechanical_spec(query: str, top_k: int = 10) -> dict:
        """Search the project's Mechanical Specification for relevant requirements.

        Use this tool to find specification requirements that apply to the
        submitted document. Search for equipment types, materials, systems,
        or standards mentioned in the submittal.

        Args:
            query: Natural language search query (e.g., "LPG gas pipe specifications",
                   "fire sprinkler system requirements", "carbon steel pipe schedule 80")
            top_k: Number of results to return (default 10, max 20)
        """
        top_k = min(top_k, 20)

        if not qdrant_client:
            return {
                "error": "Mechanical specification database is not available. "
                         "Review will proceed without spec cross-reference.",
                "found": 0,
                "results": [],
            }

        query_vector = get_single_embedding(query, settings.openai_api_key)

        try:
            response = qdrant_client.query_points(
                collection_name=MECHANICAL_SPEC_COLLECTION,
                query=query_vector,
                limit=top_k,
                score_threshold=0.25,
            )
            results = response.points
        except Exception as e:
            if "404" in str(e) or "not found" in str(e).lower():
                return {
                    "found": 0,
                    "collection": MECHANICAL_SPEC_COLLECTION,
                    "tool": "search_mechanical_spec",
                    "message": "Mechanical specification collection not available (not yet ingested).",
                    "results": [],
                }
            raise

        if not results:
            return {
                "found": 0,
                "collection": MECHANICAL_SPEC_COLLECTION,
                "tool": "search_mechanical_spec",
                "message": "No matching specification sections found for this query.",
                "results": [],
            }

        return {
            "found": len(results),
            "collection": MECHANICAL_SPEC_COLLECTION,
            "tool": "search_mechanical_spec",
            "results": _format_spec_results(results),
        }

    @tool
    def get_spec_by_section(section_number: str) -> dict:
        """Retrieve all content for a specific mechanical specification section.

        Use when you know the exact section number that applies to the submittal.

        Common sections:
        - 230000: Mechanical General Requirements
        - 211300: Fire Suppression Sprinkler Systems
        - 221116: Plumbing Piping
        - 231126: Facility Liquefied Petroleum Gas (LPG)
        - 233113: Duct Works
        - 237433: Air Handling Units

        Args:
            section_number: The 6-digit section number (e.g., "231126")
        """
        section_number = section_number.strip().replace(" ", "")

        if not qdrant_client:
            return {"error": "Mechanical specification database is not available."}

        filter_condition = Filter(
            must=[
                FieldCondition(key="section_number", match=MatchValue(value=section_number))
            ]
        )

        try:
            results, _next_offset = qdrant_client.scroll(
                collection_name=MECHANICAL_SPEC_COLLECTION,
                scroll_filter=filter_condition,
                limit=100,
            )
        except Exception as e:
            if "404" in str(e) or "not found" in str(e).lower():
                return {
                    "found": 0,
                    "collection": MECHANICAL_SPEC_COLLECTION,
                    "tool": "get_spec_by_section",
                    "message": "Mechanical specification collection not available (not yet ingested).",
                    "results": [],
                }
            raise

        if not results:
            return {
                "found": 0,
                "collection": MECHANICAL_SPEC_COLLECTION,
                "tool": "get_spec_by_section",
                "message": f"No content found for section {section_number}.",
                "results": [],
            }

        return {
            "found": len(results),
            "collection": MECHANICAL_SPEC_COLLECTION,
            "tool": "get_spec_by_section",
            "section_number": section_number,
            "results": _format_scroll_results(results),
        }

    @tool
    def get_upload_info(upload_id: str) -> dict:
        """Get metadata about an uploaded file.

        Returns filename, page count, processing status, and timing information.

        Args:
            upload_id: The upload ID to check
        """
        result = load_processing_result(upload_id)
        if not result:
            return {"error": f"No upload found with ID: {upload_id}"}

        return {
            "upload_id": upload_id,
            "filename": result.get("filename"),
            "file_type": result.get("file_type"),
            "page_count": result.get("page_count"),
            "status": result.get("status"),
            "processing_time_ms": result.get("processing_time_ms"),
            "error": result.get("error"),
        }

    @tool
    def search_architectural_spec(query: str, top_k: int = 10) -> dict:
        """Search the project's Architectural Specification for relevant requirements.

        Use for submittals related to finishes, cladding, doors, windows, waterproofing,
        tiling, paint, stonework, glazing, roofing, joinery, and architectural specialties.

        Args:
            query: Natural language search query (e.g., "aluminum window specification",
                   "stone cladding requirements", "waterproofing membrane system")
            top_k: Number of results to return (default 10, max 20)
        """
        top_k = min(top_k, 20)

        if not qdrant_client:
            return {
                "error": "Architectural specification database is not available.",
                "found": 0,
                "results": [],
            }

        query_vector = get_single_embedding(query, settings.openai_api_key)
        try:
            response = qdrant_client.query_points(
                collection_name=ARCHITECTURAL_SPEC_COLLECTION,
                query=query_vector,
                limit=top_k,
                score_threshold=0.25,
            )
            results = response.points
        except Exception as e:
            if "404" in str(e) or "not found" in str(e).lower():
                return {
                    "found": 0,
                    "collection": ARCHITECTURAL_SPEC_COLLECTION,
                    "tool": "search_architectural_spec",
                    "message": "Architectural specification collection not available (not yet ingested).",
                    "results": [],
                }
            raise

        if not results:
            return {
                "found": 0,
                "collection": ARCHITECTURAL_SPEC_COLLECTION,
                "tool": "search_architectural_spec",
                "message": "No matching architectural specification sections found.",
                "results": [],
            }

        return {
            "found": len(results),
            "collection": ARCHITECTURAL_SPEC_COLLECTION,
            "tool": "search_architectural_spec",
            "results": _format_spec_results(results),
        }

    @tool
    def get_arch_spec_by_section(section_number: str) -> dict:
        """Retrieve all content for a specific architectural specification section.

        Common sections:
        - 011100: Summary of Works
        - 081113: Hollow Metal Doors & Frames
        - 085113: Aluminum Windows
        - 093000: Tiling
        - 099100: Painting
        - 142000: Electric Elevators

        Args:
            section_number: The 6-digit section number (e.g., "085113")
        """
        section_number = section_number.strip().replace(" ", "")

        if not qdrant_client:
            return {"error": "Architectural specification database is not available."}

        filter_condition = Filter(
            must=[FieldCondition(key="section_number", match=MatchValue(value=section_number))]
        )
        try:
            results, _next_offset = qdrant_client.scroll(
                collection_name=ARCHITECTURAL_SPEC_COLLECTION,
                scroll_filter=filter_condition,
                limit=100,
            )
        except Exception as e:
            if "404" in str(e) or "not found" in str(e).lower():
                return {
                    "found": 0,
                    "collection": ARCHITECTURAL_SPEC_COLLECTION,
                    "tool": "get_arch_spec_by_section",
                    "message": "Architectural specification collection not available (not yet ingested).",
                    "results": [],
                }
            raise

        if not results:
            return {
                "found": 0,
                "collection": ARCHITECTURAL_SPEC_COLLECTION,
                "tool": "get_arch_spec_by_section",
                "message": f"No content found for section {section_number}.",
                "results": [],
            }

        return {
            "found": len(results),
            "collection": ARCHITECTURAL_SPEC_COLLECTION,
            "tool": "get_arch_spec_by_section",
            "section_number": section_number,
            "results": _format_scroll_results(results),
        }

    @tool
    def search_electrical_spec(query: str, top_k: int = 10) -> dict:
        """Search the project's Electrical Specification for relevant requirements.

        Use for submittals related to power distribution, switchboards, cables,
        generators, UPS, lighting, fire alarm, CCTV, IBMS, solar PV, and ELV systems.

        Args:
            query: Natural language search query (e.g., "low voltage switchboard specification",
                   "fire alarm detection system requirements", "diesel generator ratings")
            top_k: Number of results to return (default 10, max 20)
        """
        top_k = min(top_k, 20)

        if not qdrant_client:
            return {
                "error": "Electrical specification database is not available.",
                "found": 0,
                "results": [],
            }

        query_vector = get_single_embedding(query, settings.openai_api_key)
        try:
            response = qdrant_client.query_points(
                collection_name=ELECTRICAL_SPEC_COLLECTION,
                query=query_vector,
                limit=top_k,
                score_threshold=0.25,
            )
            results = response.points
        except Exception as e:
            if "404" in str(e) or "not found" in str(e).lower():
                return {
                    "found": 0,
                    "collection": ELECTRICAL_SPEC_COLLECTION,
                    "tool": "search_electrical_spec",
                    "message": "Electrical specification collection not available (not yet ingested).",
                    "results": [],
                }
            raise

        if not results:
            return {
                "found": 0,
                "collection": ELECTRICAL_SPEC_COLLECTION,
                "tool": "search_electrical_spec",
                "message": "No matching electrical specification sections found.",
                "results": [],
            }

        return {
            "found": len(results),
            "collection": ELECTRICAL_SPEC_COLLECTION,
            "tool": "search_electrical_spec",
            "results": _format_spec_results(results),
        }

    @tool
    def get_elec_spec_by_section(section_number: str) -> dict:
        """Retrieve all content for a specific electrical specification section.

        Common sections:
        - 260000: Electrical General Requirements
        - 262400: Low Voltage Switchboard
        - 263213: Diesel Generator
        - 263353: UPS System
        - 265000: Lighting System
        - 283100: Fire Alarm and Voice Evacuation
        - 480014: BIPV Solar Power Generation

        Args:
            section_number: The 6-digit section number (e.g., "262400")
        """
        section_number = section_number.strip().replace(" ", "")

        if not qdrant_client:
            return {"error": "Electrical specification database is not available."}

        filter_condition = Filter(
            must=[FieldCondition(key="section_number", match=MatchValue(value=section_number))]
        )
        try:
            results, _next_offset = qdrant_client.scroll(
                collection_name=ELECTRICAL_SPEC_COLLECTION,
                scroll_filter=filter_condition,
                limit=100,
            )
        except Exception as e:
            if "404" in str(e) or "not found" in str(e).lower():
                return {
                    "found": 0,
                    "collection": ELECTRICAL_SPEC_COLLECTION,
                    "tool": "get_elec_spec_by_section",
                    "message": "Electrical specification collection not available (not yet ingested).",
                    "results": [],
                }
            raise

        if not results:
            return {
                "found": 0,
                "collection": ELECTRICAL_SPEC_COLLECTION,
                "tool": "get_elec_spec_by_section",
                "message": f"No content found for section {section_number}.",
                "results": [],
            }

        return {
            "found": len(results),
            "collection": ELECTRICAL_SPEC_COLLECTION,
            "tool": "get_elec_spec_by_section",
            "section_number": section_number,
            "results": _format_scroll_results(results),
        }

    @tool
    def search_structure_spec(query: str, top_k: int = 10) -> dict:
        """Search the project's Structural Specification for relevant requirements.

        Use for submittals related to concrete, reinforcement, formwork, post-tensioning,
        precast, structural steel, GRC, welding, and structural repair works.

        Args:
            query: Natural language search query (e.g., "concrete mix design requirements",
                   "post-tensioning system specification", "reinforcing steel bar grades")
            top_k: Number of results to return (default 10, max 20)
        """
        top_k = min(top_k, 20)

        if not qdrant_client:
            return {
                "error": "Structural specification database is not available.",
                "found": 0,
                "results": [],
            }

        query_vector = get_single_embedding(query, settings.openai_api_key)
        try:
            response = qdrant_client.query_points(
                collection_name=STRUCTURE_SPEC_COLLECTION,
                query=query_vector,
                limit=top_k,
                score_threshold=0.25,
            )
            results = response.points
        except Exception as e:
            if "404" in str(e) or "not found" in str(e).lower():
                return {
                    "found": 0,
                    "collection": STRUCTURE_SPEC_COLLECTION,
                    "tool": "search_structure_spec",
                    "message": "Structural specification collection not available (not yet ingested).",
                    "results": [],
                }
            raise

        if not results:
            return {
                "found": 0,
                "collection": STRUCTURE_SPEC_COLLECTION,
                "tool": "search_structure_spec",
                "message": "No matching structural specification sections found.",
                "results": [],
            }

        return {
            "found": len(results),
            "collection": STRUCTURE_SPEC_COLLECTION,
            "tool": "search_structure_spec",
            "results": _format_spec_results(results),
        }

    @tool
    def get_structure_spec_by_section(section_number: str) -> dict:
        """Retrieve all content for a specific structural specification section.

        Common sections:
        - 03100: Formwork of Concrete
        - 03210: Reinforcing Steel
        - 03300: Concrete (Cast-in-Place)
        - 03345: Concrete Floor Finishing
        - 03400: Precast Concrete
        - 03456: Glass Reinforced Cement (GRC)
        - 03600: Post Tensioning Works

        Args:
            section_number: The 5-digit section number (e.g., "03300")
        """
        section_number = section_number.strip().replace(" ", "")

        if not qdrant_client:
            return {"error": "Structural specification database is not available."}

        filter_condition = Filter(
            must=[FieldCondition(key="section_number", match=MatchValue(value=section_number))]
        )
        try:
            results, _next_offset = qdrant_client.scroll(
                collection_name=STRUCTURE_SPEC_COLLECTION,
                scroll_filter=filter_condition,
                limit=100,
            )
        except Exception as e:
            if "404" in str(e) or "not found" in str(e).lower():
                return {
                    "found": 0,
                    "collection": STRUCTURE_SPEC_COLLECTION,
                    "tool": "get_structure_spec_by_section",
                    "message": "Structural specification collection not available (not yet ingested).",
                    "results": [],
                }
            raise

        if not results:
            return {
                "found": 0,
                "collection": STRUCTURE_SPEC_COLLECTION,
                "tool": "get_structure_spec_by_section",
                "message": f"No content found for section {section_number}.",
                "results": [],
            }

        return {
            "found": len(results),
            "collection": STRUCTURE_SPEC_COLLECTION,
            "tool": "get_structure_spec_by_section",
            "section_number": section_number,
            "results": _format_scroll_results(results),
        }

    @tool
    def search_landscape_spec(query: str, top_k: int = 10) -> dict:
        """Search the project's Landscape Specification for relevant requirements.

        Use for submittals related to external paving, irrigation systems, planting,
        pools, water features, landscape walls, metalworks, and site furnishings.

        Args:
            query: Natural language search query (e.g., "irrigation controller specification",
                   "exterior paving materials requirements", "planting soil specification")
            top_k: Number of results to return (default 10, max 20)
        """
        top_k = min(top_k, 20)

        if not qdrant_client:
            return {
                "error": "Landscape specification database is not available.",
                "found": 0,
                "results": [],
            }

        query_vector = get_single_embedding(query, settings.openai_api_key)
        try:
            response = qdrant_client.query_points(
                collection_name=LANDSCAPE_SPEC_COLLECTION,
                query=query_vector,
                limit=top_k,
                score_threshold=0.25,
            )
            results = response.points
        except Exception as e:
            if "404" in str(e) or "not found" in str(e).lower():
                return {
                    "found": 0,
                    "collection": LANDSCAPE_SPEC_COLLECTION,
                    "tool": "search_landscape_spec",
                    "message": "Landscape specification collection not available (not yet ingested).",
                    "results": [],
                }
            raise

        if not results:
            return {
                "found": 0,
                "collection": LANDSCAPE_SPEC_COLLECTION,
                "tool": "search_landscape_spec",
                "message": "No matching landscape specification sections found.",
                "results": [],
            }

        return {
            "found": len(results),
            "collection": LANDSCAPE_SPEC_COLLECTION,
            "tool": "search_landscape_spec",
            "results": _format_spec_results(results),
        }

    @tool
    def get_landscape_spec_by_section(section_number: str) -> dict:
        """Retrieve all content for a specific landscape specification section.

        Common sections:
        - 131100: Pool & Water Feature Finishes
        - 321000: Exterior Paving
        - 323200: Landscape Walls
        - 324000: Landscape Metalworks
        - 328000: Irrigation
        - 329000: Planting

        Args:
            section_number: The 6-digit section number (e.g., "328000")
        """
        section_number = section_number.strip().replace(" ", "")

        if not qdrant_client:
            return {"error": "Landscape specification database is not available."}

        filter_condition = Filter(
            must=[FieldCondition(key="section_number", match=MatchValue(value=section_number))]
        )
        try:
            results, _next_offset = qdrant_client.scroll(
                collection_name=LANDSCAPE_SPEC_COLLECTION,
                scroll_filter=filter_condition,
                limit=100,
            )
        except Exception as e:
            if "404" in str(e) or "not found" in str(e).lower():
                return {
                    "found": 0,
                    "collection": LANDSCAPE_SPEC_COLLECTION,
                    "tool": "get_landscape_spec_by_section",
                    "message": "Landscape specification collection not available (not yet ingested).",
                    "results": [],
                }
            raise

        if not results:
            return {
                "found": 0,
                "collection": LANDSCAPE_SPEC_COLLECTION,
                "tool": "get_landscape_spec_by_section",
                "message": f"No content found for section {section_number}.",
                "results": [],
            }

        return {
            "found": len(results),
            "collection": LANDSCAPE_SPEC_COLLECTION,
            "tool": "get_landscape_spec_by_section",
            "section_number": section_number,
            "results": _format_scroll_results(results),
        }

    # Map agent IDs to their tool functions
    agent_tool_map = {
        'mechanical_spec':    [search_mechanical_spec, get_spec_by_section],
        'architectural_spec': [search_architectural_spec, get_arch_spec_by_section],
        'electrical_spec':    [search_electrical_spec, get_elec_spec_by_section],
        'ts_structure':       [search_structure_spec, get_structure_spec_by_section],
        'ts_landscape':       [search_landscape_spec, get_landscape_spec_by_section],
    }

    # Always include base tools
    tools = [get_drawing_extraction, get_upload_info]

    if selected_rag_agents:
        # Only include tools for selected agents
        for agent_id in selected_rag_agents:
            if agent_id in agent_tool_map:
                tools.extend(agent_tool_map[agent_id])
    else:
        # No selection = include all (backward compatibility)
        for agent_tools in agent_tool_map.values():
            tools.extend(agent_tools)

    return tools
