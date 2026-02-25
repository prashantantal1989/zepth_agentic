"""Ingest FIDIC General Conditions PDF into Qdrant.

Usage:
    cd /var/www/html/Document_AI
    python -m scripts.ingest_fidic --pdf "FIDIC Condition of Contract (General Conditions).pdf"
"""

from __future__ import annotations

import argparse
import logging
import re
import sys
import uuid

from qdrant_client.models import Distance, PayloadSchemaType, PointStruct, VectorParams

from backend.config import get_settings
from backend.rag.chunker import chunk_pages, extract_pages
from backend.rag.client import create_qdrant_client
from backend.rag.embeddings import EMBEDDING_DIMENSIONS, get_embeddings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

COLLECTION_NAME = "fidic_general_conditions"

# Regex patterns for FIDIC clause/sub-clause headings
# Matches patterns like "1 General Provisions", "1.1 Definitions", "13.2.1 Variation by Instruction"
_CLAUSE_RE = re.compile(
    r"(?:^|\n)\s*"
    r"(?P<clause>\d{1,2})"                         # main clause number
    r"(?:\.(?P<sub>\d{1,2})"                        # optional sub-clause
    r"(?:\.(?P<subsub>\d{1,2}))?)?"                 # optional sub-sub-clause
    r"\s+(?P<title>[A-Z][A-Za-z,\s\-&/()]+)"       # title starting with uppercase
)


def extract_fidic_metadata(text: str) -> dict:
    """Extract FIDIC clause/sub-clause metadata from chunk text.

    Scans for clause heading patterns and returns metadata about the
    most specific (deepest) clause found in the chunk.
    """
    metadata: dict = {}
    matches = list(_CLAUSE_RE.finditer(text))

    if not matches:
        return metadata

    # Use the first match as the primary clause context
    m = matches[0]
    clause_num = m.group("clause")
    sub_num = m.group("sub")
    subsub_num = m.group("subsub")
    title = m.group("title").strip()

    metadata["clause_number"] = clause_num

    if subsub_num:
        metadata["sub_clause_number"] = f"{clause_num}.{sub_num}.{subsub_num}"
        metadata["sub_clause_title"] = title
        metadata["hierarchy_path"] = f"Clause {clause_num} > {clause_num}.{sub_num} > {clause_num}.{sub_num}.{subsub_num}"
    elif sub_num:
        metadata["sub_clause_number"] = f"{clause_num}.{sub_num}"
        metadata["sub_clause_title"] = title
        metadata["hierarchy_path"] = f"Clause {clause_num} > {clause_num}.{sub_num}"
    else:
        metadata["clause_title"] = title
        metadata["hierarchy_path"] = f"Clause {clause_num}"

    return metadata


def main():
    parser = argparse.ArgumentParser(description="Ingest FIDIC PDF into Qdrant")
    parser.add_argument("--pdf", required=True, help="Path to the FIDIC General Conditions PDF")
    parser.add_argument("--chunk-size", type=int, default=600, help="Chunk size in words")
    parser.add_argument("--chunk-overlap", type=int, default=80, help="Chunk overlap in words")
    parser.add_argument("--batch-size", type=int, default=50, help="Embedding batch size")
    parser.add_argument("--recreate", action="store_true", help="Delete and recreate the collection")
    args = parser.parse_args()

    settings = get_settings()

    if not settings.qdrant_url or not settings.qdrant_api_key:
        logger.error("QDRANT_URL and QDRANT_API_KEY must be set in .env")
        sys.exit(1)

    # 1. Extract pages
    logger.info("Extracting pages from %s", args.pdf)
    pages = extract_pages(args.pdf)

    # 2. Chunk with FIDIC metadata extractor
    logger.info("Chunking pages (size=%d, overlap=%d)", args.chunk_size, args.chunk_overlap)
    chunks = chunk_pages(
        pages,
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        metadata_extractor=extract_fidic_metadata,
    )
    logger.info("Total chunks: %d", len(chunks))

    # 3. Connect to Qdrant
    client = create_qdrant_client(settings.qdrant_url, settings.qdrant_api_key)

    # 4. Create or recreate collection
    existing = [c.name for c in client.get_collections().collections]
    if args.recreate and COLLECTION_NAME in existing:
        logger.info("Deleting existing collection '%s'", COLLECTION_NAME)
        client.delete_collection(COLLECTION_NAME)
        existing.remove(COLLECTION_NAME)

    if COLLECTION_NAME not in existing:
        logger.info("Creating collection '%s' (dim=%d, cosine)", COLLECTION_NAME, EMBEDDING_DIMENSIONS)
        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(
                size=EMBEDDING_DIMENSIONS,
                distance=Distance.COSINE,
            ),
        )
        # Create payload indexes for clause-based filtering
        for field in ("clause_number", "sub_clause_number"):
            client.create_payload_index(
                collection_name=COLLECTION_NAME,
                field_name=field,
                field_schema=PayloadSchemaType.KEYWORD,
            )
        logger.info("Created keyword indexes on clause_number, sub_clause_number")
    else:
        logger.info("Collection '%s' already exists, upserting", COLLECTION_NAME)

    # 5. Embed in batches and upsert
    total_upserted = 0
    for batch_start in range(0, len(chunks), args.batch_size):
        batch = chunks[batch_start : batch_start + args.batch_size]
        texts = [c.text for c in batch]

        logger.info(
            "Embedding batch %d–%d of %d",
            batch_start, batch_start + len(batch) - 1, len(chunks),
        )
        vectors = get_embeddings(texts, settings.openai_api_key)

        points = []
        for chunk, vector in zip(batch, vectors):
            payload = {
                "text": chunk.text,
                "chunk_index": chunk.chunk_index,
                "page_start": chunk.page_start,
                "page_end": chunk.page_end,
                "source": "FIDIC General Conditions",
                **chunk.metadata,
            }
            points.append(
                PointStruct(
                    id=str(uuid.uuid4()),
                    vector=vector,
                    payload=payload,
                )
            )

        # Upsert in smaller sub-batches to avoid timeout with remote Qdrant cloud
        upsert_batch_size = 10
        for i in range(0, len(points), upsert_batch_size):
            sub_batch = points[i : i + upsert_batch_size]
            client.upsert(collection_name=COLLECTION_NAME, points=sub_batch)
            total_upserted += len(sub_batch)
        logger.info("Upserted %d points (total: %d)", len(points), total_upserted)

    # 6. Verify
    collection_info = client.get_collection(COLLECTION_NAME)
    logger.info(
        "Ingestion complete. Collection '%s' has %d vectors.",
        COLLECTION_NAME, collection_info.points_count,
    )


if __name__ == "__main__":
    main()
