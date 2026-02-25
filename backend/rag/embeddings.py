"""OpenAI embedding wrapper — shared by all RAG agents and ingestion scripts."""

from __future__ import annotations

import logging

from openai import OpenAI

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536


def get_embeddings(texts: list[str], api_key: str) -> list[list[float]]:
    """Embed a batch of texts using OpenAI's embedding API.

    Args:
        texts: List of strings to embed.
        api_key: OpenAI API key.

    Returns:
        List of embedding vectors (each a list of floats).
    """
    client = OpenAI(api_key=api_key)
    response = client.embeddings.create(
        model=EMBEDDING_MODEL,
        input=texts,
        dimensions=EMBEDDING_DIMENSIONS,
    )
    return [item.embedding for item in response.data]


def get_single_embedding(text: str, api_key: str) -> list[float]:
    """Embed a single text string. Used at query time."""
    return get_embeddings([text], api_key)[0]
