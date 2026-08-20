"""Closed-RFI memory store — Qdrant `closed_rfis` collection.

Design rules (from the team plan's "Learning memory" pointers):
- Only signed outcomes teach: each point is one closed RFI's question + the
  officially signed answer. Unsigned comments and abandoned drafts never enter.
- Strictly per-project: every query filters on project_id — never cross-project.
- Retrieval, not retraining: consumers are shown the most similar past signed
  decisions; the model never changes.
- Commercial overrides are stored but excluded from precedent/duplicate queries.
- Reversible: entries can be deleted and behaviour follows.
- Fail-open: Qdrant down or unconfigured → every function degrades gracefully
  (ingest/search return False/[]); the review must never block on the memory.
"""
from __future__ import annotations

import logging
import re
import uuid
from typing import Any

from backend.config import get_settings
from backend.rag.embeddings import get_single_embedding

logger = logging.getLogger(__name__)

COLLECTION = "closed_rfis"
VECTOR_SIZE = 1536  # text-embedding-3-small

_TAG_RE = re.compile(r"<[^>]+>")


def _clean(text: str | None) -> str:
    """Rich-text fields arrive as HTML — strip tags for embedding and display."""
    return re.sub(r"\s+", " ", _TAG_RE.sub(" ", text or "")).strip()

_client: Any = None
_collection_ready = False


def _qdrant():
    """Lazy singleton QdrantClient; None when Qdrant is unconfigured/unreachable."""
    global _client
    if _client is not None:
        return _client
    settings = get_settings()
    if not settings.qdrant_url:
        logger.warning("[RFI-MEMORY] Qdrant not configured — memory disabled")
        return None
    try:
        from qdrant_client import QdrantClient

        _client = QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key, timeout=30)
    except Exception as e:
        logger.warning("[RFI-MEMORY] Qdrant client init failed: %s", e)
        return None
    return _client


def _ensure_collection(client) -> bool:
    global _collection_ready
    if _collection_ready:
        return True
    try:
        from qdrant_client import models

        if not client.collection_exists(COLLECTION):
            client.create_collection(
                COLLECTION,
                vectors_config=models.VectorParams(size=VECTOR_SIZE, distance=models.Distance.COSINE),
            )
            logger.info("[RFI-MEMORY] created collection %r", COLLECTION)
        # Every filtered field needs a payload index (required by Qdrant Cloud)
        for field, schema in (
            ("project_id", models.PayloadSchemaType.INTEGER),
            ("rfi_id", models.PayloadSchemaType.KEYWORD),
            ("commercial_override", models.PayloadSchemaType.BOOL),
        ):
            try:
                client.create_payload_index(COLLECTION, field_name=field, field_schema=schema)
            except Exception:
                pass  # index already exists
        _collection_ready = True
        return True
    except Exception as e:
        logger.warning("[RFI-MEMORY] ensure_collection failed: %s", e)
        return False


def _point_id(project_id: int, rfi_id: str) -> str:
    """Deterministic point id — re-ingesting the same RFI overwrites its point."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"zepth/closed_rfi/{project_id}/{rfi_id}"))


def ingest_closed_rfi(
    *,
    project_id: int,
    rfi_id: str,
    rfi_number: str = "",
    title: str = "",
    question: str = "",
    official_response: str = "",
    rfi_type: str = "",
    discipline: str = "",
    closed_at: str = "",
    commercial_override: bool = False,
) -> bool:
    """Idempotent upsert of one closed RFI. Returns False (never raises) on failure."""
    client = _qdrant()
    if client is None or not _ensure_collection(client):
        return False
    if not (question or title) or not official_response:
        logger.info("[RFI-MEMORY] skip rfi=%s — no question or no signed answer", rfi_id)
        return False
    try:
        from qdrant_client import models

        title_c, question_c, answer_c = _clean(title), _clean(question), _clean(official_response)
        text = f"{title_c}\n{question_c}".strip()
        vector = get_single_embedding(text[:6000], get_settings().openai_api_key)
        client.upsert(
            COLLECTION,
            points=[
                models.PointStruct(
                    id=_point_id(project_id, str(rfi_id)),
                    vector=vector,
                    payload={
                        "project_id": int(project_id),
                        "rfi_id": str(rfi_id),
                        "rfi_number": rfi_number or "",
                        "title": title_c[:500],
                        "question": question_c[:4000],
                        "official_response": answer_c[:4000],
                        "rfi_type": rfi_type or "",
                        "discipline": discipline or "",
                        "closed_at": closed_at or "",
                        "commercial_override": bool(commercial_override),
                    },
                )
            ],
        )
        logger.info("[RFI-MEMORY] ingested closed RFI %s (project %s)", rfi_id, project_id)
        return True
    except Exception as e:
        logger.warning("[RFI-MEMORY] ingest failed for rfi=%s: %s", rfi_id, e)
        return False


def search_closed_rfis(
    *,
    project_id: int,
    query_text: str,
    limit: int = 5,
    exclude_rfi_id: str | None = None,
    include_commercial_override: bool = False,
) -> list[dict]:
    """Most similar closed RFIs within ONE project. Returns [] on any failure."""
    client = _qdrant()
    if client is None or not _ensure_collection(client) or not (query_text or "").strip():
        return []
    try:
        from qdrant_client import models

        vector = get_single_embedding(_clean(query_text)[:6000], get_settings().openai_api_key)
        must = [models.FieldCondition(key="project_id", match=models.MatchValue(value=int(project_id)))]
        must_not = []
        if not include_commercial_override:
            must_not.append(
                models.FieldCondition(key="commercial_override", match=models.MatchValue(value=True))
            )
        if exclude_rfi_id is not None:
            must_not.append(
                models.FieldCondition(key="rfi_id", match=models.MatchValue(value=str(exclude_rfi_id)))
            )
        res = client.query_points(
            collection_name=COLLECTION,
            query=vector,
            limit=limit,
            query_filter=models.Filter(must=must, must_not=must_not or None),
            with_payload=True,
        )
        return [{"score": float(h.score), **(h.payload or {})} for h in res.points]
    except Exception as e:
        logger.warning("[RFI-MEMORY] search failed: %s", e)
        return []


def delete_closed_rfi(*, project_id: int, rfi_id: str) -> bool:
    """Remove one RFI from the memory (reversibility — behaviour follows)."""
    client = _qdrant()
    if client is None or not _ensure_collection(client):
        return False
    try:
        client.delete(COLLECTION, points_selector=[_point_id(project_id, str(rfi_id))])
        logger.info("[RFI-MEMORY] deleted closed RFI %s (project %s)", rfi_id, project_id)
        return True
    except Exception as e:
        logger.warning("[RFI-MEMORY] delete failed for rfi=%s: %s", rfi_id, e)
        return False
