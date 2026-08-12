"""Retrieval helpers — spec RAG, compliance RAG, materials, doc register search."""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from backend.config import get_settings
from backend.rfi_review import api_helpers as dr_tools

logger = logging.getLogger(__name__)

# ── Collection maps ────────────────────────────────────────────────────────

DISCIPLINE_TO_COLLECTION = {
    "mechanical": "mechanical_spec",
    "architectural": "architectural_spec",
    "electrical": "electrical_spec",
    "structural": "ts_structure",
    "landscape": "ts_landscape",
}

COMPLIANCE_COLLECTION = {
    "DBC": "dubai_building_code",
    "FIDIC": "fidic_general_conditions",
}


# ── Spec RAG ───────────────────────────────────────────────────────────────

async def call_spec_rag(
    discipline: str,
    spec_section: str,
    title: str,
    description: str,
    selected_rag_agents: list[str] | None = None,
    rfi_type: str = "",
) -> list:
    """Search Qdrant spec collections. Uses selected_rag_agents if provided, else auto-detect from discipline."""
    settings = get_settings()
    if not settings.qdrant_url:
        logger.warning("[SPEC-RAG] qdrant_url not configured — skipping spec RAG")
        return []

    from backend.rag.client import create_qdrant_client
    from backend.rag.embeddings import get_single_embedding

    # Determine which collections to search
    if selected_rag_agents:
        collections = list(selected_rag_agents)
    else:
        disc_lower = (discipline or "").lower()
        collections = []
        for key, col in DISCIPLINE_TO_COLLECTION.items():
            if key in disc_lower:
                collections.append(col)
        if not collections:
            collections = list(DISCIPLINE_TO_COLLECTION.values())

    logger.info("[SPEC-RAG] Will search collections: %s (source=%s)",
                collections, "user-selected" if selected_rag_agents else "auto-detect")

    query = f"{title} {(description or '')[:500]}".strip()
    if not query:
        query = f"{rfi_type or ''} {discipline or ''} clash discrepancy drawing".strip()
        logger.warning("[SPEC-RAG] Empty title/description — using fallback query: %r", query)
    if spec_section:
        query = f"{spec_section} {query}"

    query_vector = get_single_embedding(query, settings.openai_api_key)
    qdrant = create_qdrant_client(settings.qdrant_url, settings.qdrant_api_key)

    results = []
    for col in collections:
        try:
            resp = qdrant.query_points(
                collection_name=col,
                query=query_vector,
                limit=5,
                score_threshold=0.25,
            )
            for pt in resp.points:
                payload = pt.payload or {}
                results.append({
                    "ref": f"{col}:{payload.get('section_number', '')} {payload.get('section_title', '')}".strip(),
                    "text": (payload.get("text", "") or "")[:600],
                    "score": round(pt.score, 4) if hasattr(pt, "score") else None,
                    "collection": col,
                    "section_number": payload.get("section_number", ""),
                    "section_title": payload.get("section_title", ""),
                })
            logger.info("[SPEC-RAG] collection=%s found=%d", col, len(resp.points))
        except Exception as e:
            logger.warning("[SPEC-RAG] collection=%s failed: %s", col, e)

    logger.info("[SPEC-RAG] Total spec chunks returned: %d", len(results))
    return results


# ── Compliance RAG ─────────────────────────────────────────────────────────

async def call_compliance_rag(codes: list[str], title: str, description: str) -> list:
    """Search DBC / FIDIC Qdrant collections for compliance codes."""
    if not codes:
        return []

    settings = get_settings()
    if not settings.qdrant_url:
        logger.warning("[CODE-RAG] qdrant_url not configured — skipping compliance RAG")
        return []

    from backend.rag.embeddings import get_single_embedding
    from backend.rag.client import create_qdrant_client

    query_vector = get_single_embedding(
        f"{title} {(description or '')[:500]}", settings.openai_api_key
    )
    qdrant = create_qdrant_client(settings.qdrant_url, settings.qdrant_api_key)

    results = []
    for code_key in codes:
        col = COMPLIANCE_COLLECTION.get(code_key)
        if not col:
            logger.warning("[CODE-RAG] Unknown code key: %s — skipping", code_key)
            continue
        try:
            resp = qdrant.query_points(
                collection_name=col,
                query=query_vector,
                limit=5,
                score_threshold=0.25,
            )
            for pt in resp.points:
                payload = pt.payload or {}
                results.append({
                    "ref": f"{col}:{payload.get('section_number', '')}".strip(),
                    "text": (payload.get("text", "") or "")[:600],
                    "score": round(pt.score, 4) if hasattr(pt, "score") else None,
                    "collection": col,
                })
            logger.info("[CODE-RAG] collection=%s found=%d", col, len(resp.points))
        except Exception as e:
            logger.warning("[CODE-RAG] collection=%s failed: %s", col, e)

    logger.info("[CODE-RAG] Total compliance chunks returned: %d", len(results))
    return results


# ── Materials schedule ─────────────────────────────────────────────────────

async def lookup_materials_schedule(project_id: int) -> dict:
    settings = get_settings()
    base = Path(settings.ai_materials_schedule_path)
    fp = base / f"{project_id}.json"
    if not fp.exists():
        return {}
    try:
        return json.loads(fp.read_text())
    except Exception as e:
        logger.warning("materials schedule load failed: %s", e)
        return {}


# ── Doc register search ───────────────────────────────────────────────────

async def search_doc_register(auth, project_id: int, discipline: str, query: str, ifc_docs: dict) -> dict:
    def _search():
        try:
            return dr_tools.get_documents_search(
                project_id=project_id, discipline=discipline, query=query, auth=auth
            )
        except Exception as e:
            logger.warning("doc_register search failed: %s", e)
            return {}

    result = await asyncio.to_thread(_search)
    # Intersect with IFC gate
    if isinstance(result, dict) and "documents" in result:
        before = len(result.get("documents", []))
        result["documents"] = [
            d for d in result.get("documents", []) if d.get("id") in ifc_docs
        ]
        after = len(result["documents"])
        logger.info("[DOC-REG] Doc register search: %d found, %d passed IFC gate", before, after)
    return result if isinstance(result, dict) else {}
