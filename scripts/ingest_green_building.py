"""Ingest Dubai Green Building Regulations PDF into Qdrant.

The PDF has a native text layer — no OCR required.

Usage:
    cd /var/www/html/Document_AI
    python -m scripts.ingest_green_building \\
        --pdf "Greenbuilding_Eng (2).pdf"

    # Force recreate the collection:
    python -m scripts.ingest_green_building \\
        --pdf "Greenbuilding_Eng (2).pdf" --recreate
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

COLLECTION_NAME = "green_building"

# ---------------------------------------------------------------------------
# Regex patterns for Dubai Green Building Regulations structure
#
# Regulation numbering scheme: NNN.NN  (e.g., 101.01, 304.03, 502.04)
#   Section  N     – "Section One: Administration" / "Section 100"
#   Chapter  NNN   – "Chapter 1: General" (within a section)
#   Regulation NNN.NN – "101.01  Title"
# ---------------------------------------------------------------------------

_SECTION_RE = re.compile(
    r"(?:^|\n)\s*Section\s+(?:One|Two|Three|Four|Five|Six|Seven|Eight|\d{1,2})"
    r"[:\s]+(?P<title>[A-Za-z &\-/]+)",
    re.MULTILINE | re.IGNORECASE,
)

_CHAPTER_RE = re.compile(
    r"(?:^|\n)\s*Chapter\s+(?P<chap>\d{1,2})[:\s]+(?P<title>[A-Za-z &\-/,]+)",
    re.MULTILINE | re.IGNORECASE,
)

_REGULATION_RE = re.compile(
    r"(?:^|\n)\s*(?P<reg>\d{3}\.\d{2})\s+(?P<title>[A-Z][A-Za-z0-9 ,\-&/()'\"]*)",
    re.MULTILINE,
)

_SECTION_NUMBER_MAP = {
    "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8",
}


def extract_green_building_metadata(text: str) -> dict:
    """Extract Green Building regulation/section/chapter metadata from chunk text.

    Returns metadata about the most specific structural element in the chunk.
    """
    metadata: dict = {}

    reg_matches = list(_REGULATION_RE.finditer(text))
    chapter_matches = list(_CHAPTER_RE.finditer(text))
    section_matches = list(_SECTION_RE.finditer(text))

    if reg_matches:
        m = reg_matches[0]
        reg_num = m.group("reg")          # e.g. "502.04"
        reg_title = m.group("title").strip()
        section_num = reg_num[:1]         # first digit = section number

        metadata["regulation_number"] = reg_num
        metadata["regulation_title"] = reg_title
        metadata["section_number"] = section_num
        metadata["hierarchy_path"] = f"Section {section_num} > Regulation {reg_num}"

        # Try to find chapter context
        if chapter_matches:
            chap = chapter_matches[0]
            metadata["chapter_number"] = chap.group("chap")
            metadata["chapter_title"] = chap.group("title").strip()
            metadata["hierarchy_path"] = (
                f"Section {section_num} > "
                f"Chapter {chap.group('chap')} > "
                f"Regulation {reg_num}"
            )

    elif chapter_matches:
        chap = chapter_matches[0]
        metadata["chapter_number"] = chap.group("chap")
        metadata["chapter_title"] = chap.group("title").strip()

        # Derive section number if possible
        if section_matches:
            s = section_matches[0]
            title = s.group("title").strip()
            raw = title.lower().split(":")[0].split()[0] if title else ""
            section_num = _SECTION_NUMBER_MAP.get(raw, raw)
            metadata["section_number"] = section_num
            metadata["section_title"] = title
            metadata["hierarchy_path"] = (
                f"Section {section_num} > Chapter {chap.group('chap')}"
            )

    elif section_matches:
        s = section_matches[0]
        title = s.group("title").strip()
        raw = title.lower().split(":")[0].split()[0] if title else ""
        section_num = _SECTION_NUMBER_MAP.get(raw, raw)
        metadata["section_number"] = section_num
        metadata["section_title"] = title
        metadata["hierarchy_path"] = f"Section {section_num}"

    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ingest Dubai Green Building Regulations PDF into Qdrant"
    )
    parser.add_argument(
        "--pdf",
        required=True,
        help="Path to the Green Building Regulations PDF",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=600,
        help="Chunk size in words (default: 600)",
    )
    parser.add_argument(
        "--chunk-overlap",
        type=int,
        default=80,
        help="Chunk overlap in words (default: 80)",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=50,
        help="Embedding batch size (default: 50)",
    )
    parser.add_argument(
        "--recreate",
        action="store_true",
        help="Delete and recreate the Qdrant collection before ingesting",
    )
    args = parser.parse_args()

    settings = get_settings()

    if not settings.qdrant_url or not settings.qdrant_api_key:
        logger.error("QDRANT_URL and QDRANT_API_KEY must be set in .env")
        sys.exit(1)

    # 1. Extract text from PDF
    logger.info("Extracting text from: %s", args.pdf)
    pages = extract_pages(args.pdf)

    if not pages:
        logger.error("No text extracted from '%s'. Check the PDF.", args.pdf)
        sys.exit(1)

    logger.info("Extracted %d pages with text", len(pages))

    # 2. Chunk with Green Building metadata extractor
    logger.info(
        "Chunking (chunk_size=%d, overlap=%d)",
        args.chunk_size,
        args.chunk_overlap,
    )
    chunks = chunk_pages(
        pages,
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        metadata_extractor=extract_green_building_metadata,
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
        logger.info(
            "Creating collection '%s' (dim=%d, cosine)",
            COLLECTION_NAME,
            EMBEDDING_DIMENSIONS,
        )
        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(
                size=EMBEDDING_DIMENSIONS,
                distance=Distance.COSINE,
            ),
        )
        for field_name in ("section_number", "regulation_number", "chapter_number"):
            client.create_payload_index(
                collection_name=COLLECTION_NAME,
                field_name=field_name,
                field_schema=PayloadSchemaType.KEYWORD,
            )
        logger.info(
            "Created keyword indexes on: section_number, regulation_number, chapter_number"
        )
    else:
        logger.info("Collection '%s' already exists — upserting", COLLECTION_NAME)

    # 5. Embed and upsert
    total_upserted = 0
    for batch_start in range(0, len(chunks), args.batch_size):
        batch = chunks[batch_start : batch_start + args.batch_size]
        texts = [c.text for c in batch]

        logger.info(
            "Embedding batch %d–%d of %d",
            batch_start,
            batch_start + len(batch) - 1,
            len(chunks),
        )
        vectors = get_embeddings(texts, settings.openai_api_key)

        points = []
        for chunk, vector in zip(batch, vectors):
            payload = {
                "text": chunk.text,
                "chunk_index": chunk.chunk_index,
                "page_start": chunk.page_start,
                "page_end": chunk.page_end,
                "source": "Dubai Green Building Regulations & Specifications",
                **chunk.metadata,
            }
            points.append(
                PointStruct(
                    id=str(uuid.uuid4()),
                    vector=vector,
                    payload=payload,
                )
            )

        sub_batch_size = 10
        for i in range(0, len(points), sub_batch_size):
            sub = points[i : i + sub_batch_size]
            client.upsert(collection_name=COLLECTION_NAME, points=sub)
            total_upserted += len(sub)

        logger.info("Upserted %d points (total: %d)", len(points), total_upserted)

    # 6. Verify
    info = client.get_collection(COLLECTION_NAME)
    logger.info(
        "Ingestion complete. Collection '%s' has %d vectors.",
        COLLECTION_NAME,
        info.points_count,
    )


if __name__ == "__main__":
    main()
