"""OpenAI embedding wrapper — shared by all RAG agents and ingestion scripts."""

from __future__ import annotations

import logging
from functools import lru_cache

from openai import OpenAI

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536


@lru_cache(maxsize=4)
def _client(api_key: str) -> OpenAI:
    """Reuse the OpenAI client (and its connection pool) across calls —
    rebuilding it per request adds hundreds of ms of TLS/setup latency."""
    return OpenAI(api_key=api_key)


def get_embeddings(texts: list[str], api_key: str) -> list[list[float]]:
    """Embed a batch of texts using OpenAI's embedding API.

    Args:
        texts: List of strings to embed.
        api_key: OpenAI API key.

    Returns:
        List of embedding vectors (each a list of floats).
    """
    response = _client(api_key).embeddings.create(
        model=EMBEDDING_MODEL,
        input=texts,
        dimensions=EMBEDDING_DIMENSIONS,
    )
    return [item.embedding for item in response.data]


def get_single_embedding(text: str, api_key: str) -> list[float]:
    """Embed a single text string. Used at query time."""
    return get_embeddings([text], api_key)[0]
