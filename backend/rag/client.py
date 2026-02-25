"""Qdrant client factory — called once at startup, stored on app.state."""

from __future__ import annotations

import logging

from qdrant_client import QdrantClient

logger = logging.getLogger(__name__)


def create_qdrant_client(url: str, api_key: str) -> QdrantClient:
    """Create and return a QdrantClient connected to the given cloud instance."""
    client = QdrantClient(url=url, api_key=api_key, timeout=120)
    logger.info("Qdrant client connected to %s", url)
    return client
