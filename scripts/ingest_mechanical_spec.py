"""Ingest Mechanical Specification PDF into Qdrant.

Usage:
    cd /var/www/html/Document_AI
    python -m scripts.ingest_mechanical_spec --pdf "Mechanical Specification.pdf"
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

COLLECTION_NAME = "mechanical_spec"

# ── Regex patterns for Mechanical Specification section headings ──

# Matches "SECTION 23 00 00" or "SECTION 230000" style headings
_SECTION_RE = re.compile(
    r"(?:^|\n)\s*SECTION\s+(?P<section>\d{2}\s*\d{2}\s*\d{2})\b"
    r"(?:\s+(?P<title>[A-Z][A-Za-z,\s\-&/()]+))?",
    re.IGNORECASE,
)

# Matches "DIV.21", "DIV.22", "DIV.23" or "DIV 21" division headings
_DIV_RE = re.compile(
    r"(?:^|\n)\s*DIV\.?\s*(?P<div>\d{2})\s+(?P<title>[A-Z][A-Za-z,\s\-&/()]+)",
    re.IGNORECASE,
)

# Matches spec section numbers like "230000", "211300", "221116" in table of contents
_SPEC_NUM_RE = re.compile(
    r"(?:^|\n)\s*(?P<num>\d{6})\s+(?P<title>[A-Z][A-Za-z,\s\-&/()]+)",
)

# Matches PART headings like "PART 1 - GENERAL", "PART 2 - PRODUCTS"
_PART_RE = re.compile(
    r"(?:^|\n)\s*PART\s+(?P<part>\d)\s*[-–—]\s*(?P<title>[A-Z][A-Za-z,\s\-&/()]+)",
    re.IGNORECASE,
)

# Matches numbered sub-sections like "2.1", "3.2.1"
_SUBSECTION_RE = re.compile(
    r"(?:^|\n)\s*(?P<num>\d\.\d+(?:\.\d+)?)\s+(?P<title>[A-Z][A-Za-z,\s\-&/()]+)",
)

# Division mapping for classification
DIVISION_MAP = {
    "21": "Fire Fighting",
    "22": "Plumbing",
    "23": "HVAC & General Mechanical",
}


def extract_mechanical_metadata(text: str) -> dict:
    """Extract mechanical specification metadata from chunk text.

    Scans for section headings, division markers, part headings, and
    sub-section numbers. Returns metadata about the most relevant
    classification found.
    """
    metadata: dict = {}

    # Try SECTION heading first (most specific)
    section_match = _SECTION_RE.search(text)
    if section_match:
        raw_section = section_match.group("section").replace(" ", "")
        metadata["section_number"] = raw_section
        title = section_match.group("title")
        if title:
            metadata["section_title"] = title.strip()
        # Derive division from first 2 digits
        div_num = raw_section[:2]
        if div_num in DIVISION_MAP:
            metadata["division"] = div_num
            metadata["division_name"] = DIVISION_MAP[div_num]

    # Try 6-digit spec number (from TOC or headers)
    if "section_number" not in metadata:
        spec_match = _SPEC_NUM_RE.search(text)
        if spec_match:
            num = spec_match.group("num")
            metadata["section_number"] = num
            title = spec_match.group("title")
            if title:
                metadata["section_title"] = title.strip()
            div_num = num[:2]
            if div_num in DIVISION_MAP:
                metadata["division"] = div_num
                metadata["division_name"] = DIVISION_MAP[div_num]

    # Try DIV heading
    div_match = _DIV_RE.search(text)
    if div_match and "division" not in metadata:
        div_num = div_match.group("div")
        metadata["division"] = div_num
        if div_num in DIVISION_MAP:
            metadata["division_name"] = DIVISION_MAP[div_num]

    # Try PART heading
    part_match = _PART_RE.search(text)
    if part_match:
        metadata["part_number"] = part_match.group("part")
        metadata["part_title"] = part_match.group("title").strip()

    # Try sub-section number
    sub_match = _SUBSECTION_RE.search(text)
    if sub_match:
        metadata["subsection_number"] = sub_match.group("num")
        sub_title = sub_match.group("title")
        if sub_title:
            metadata["subsection_title"] = sub_title.strip()

    return metadata


def main():
    parser = argparse.ArgumentParser(description="Ingest Mechanical Specification PDF into Qdrant")
    parser.add_argument("--pdf", required=True, help="Path to the Mechanical Specification PDF")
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
    logger.info("Extracted %d pages", len(pages))

    # 2. Chunk with mechanical spec metadata extractor
    logger.info("Chunking pages (size=%d, overlap=%d)", args.chunk_size, args.chunk_overlap)
    chunks = chunk_pages(
        pages,
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        metadata_extractor=extract_mechanical_metadata,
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
        # Create payload indexes for section-based filtering
        for field in ("section_number", "division"):
            client.create_payload_index(
                collection_name=COLLECTION_NAME,
                field_name=field,
                field_schema=PayloadSchemaType.KEYWORD,
            )
        logger.info("Created keyword indexes on section_number, division")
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
                "source": "Mechanical Specification - MarCasa Project",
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
