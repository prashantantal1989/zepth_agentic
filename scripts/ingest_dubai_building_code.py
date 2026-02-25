"""Ingest Dubai Building Code 2021 from a structured text file into Qdrant.

The text file uses '--- PAGE BREAK ---' as page separators.
No OCR is required — the file is plain text.

Usage:
    cd /var/www/html/Document_AI
    python -m scripts.ingest_dubai_building_code \\
        --txt Dubai_Building_Code_2021_LightStructured.txt

    # Force recreate the Qdrant collection:
    python -m scripts.ingest_dubai_building_code \\
        --txt Dubai_Building_Code_2021_LightStructured.txt --recreate
"""

from __future__ import annotations

import argparse
import logging
import re
import sys
import uuid
from pathlib import Path

from qdrant_client.models import Distance, PayloadSchemaType, PointStruct, VectorParams

from backend.config import get_settings
from backend.rag.chunker import Chunk, chunk_pages
from backend.rag.client import create_qdrant_client
from backend.rag.embeddings import EMBEDDING_DIMENSIONS, get_embeddings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

COLLECTION_NAME = "dubai_building_code"

PAGE_SEPARATOR = "--- PAGE BREAK ---"

# ---------------------------------------------------------------------------
# Regex patterns for Dubai Building Code structure
#
# The DBC uses a letter-based Part system:
#   Part A: General         Part B: Architecture     Part C: Accessibility
#   Part D: Vertical Transportation  Part E: Building Envelope
#   Part F: Structure       Part G: Incoming Utilities
#   Part H: Indoor Environment   Part J: Security    Part K: Villas
#
# Clause numbering: Letter.Number[.Number...] e.g. A.2.1, B.4.3.2, F.6.1
# ---------------------------------------------------------------------------

# Matches "Part A: General" or "Part B Architecture" in word-joined chunk text
_PART_RE = re.compile(
    r"\bPart\s+([A-K]):?\s+([A-Za-z][A-Za-z ]{2,40}?)(?=\s[A-Z]|\s*$|\s+[A-K]\.)",
    re.MULTILINE | re.IGNORECASE,
)

# Matches clause numbers like A.1, B.4.3, H.2.1.4 in word-joined text
_CLAUSE_RE = re.compile(
    r"\b([A-K])\.(\d+(?:\.\d+)*)\b",
)

# Repeated page header: "Dubai Building Code Part X: Name X N"
_PAGE_HEADER_RE = re.compile(
    r"Dubai\s+Building\s+Code\s+(?:Part\s+[A-K][^\n]{0,40}\s+)?[A-K]\s+\d+\s*",
    re.IGNORECASE,
)

_PART_NAME_MAP = {
    "A": "General",
    "B": "Architecture",
    "C": "Accessibility",
    "D": "Vertical Transportation",
    "E": "Building Envelope",
    "F": "Structure",
    "G": "Incoming Utilities",
    "H": "Indoor Environment",
    "J": "Security",
    "K": "Villas",
}


def extract_pages_from_txt(txt_path: str | Path) -> list[dict]:
    """Split a PAGE BREAK delimited text file into page dicts compatible with chunk_pages().

    Returns:
        List of dicts with keys: page_number (1-based), text.
    """
    path = Path(txt_path)
    if not path.exists():
        raise FileNotFoundError(f"Text file not found: {path}")

    content = path.read_text(encoding="utf-8", errors="replace")
    raw_pages = content.split(PAGE_SEPARATOR)

    pages: list[dict] = []
    for i, raw in enumerate(raw_pages, start=1):
        # Strip repetitive page headers ("Dubai Building Code / Part X: Name / X N")
        cleaned = _PAGE_HEADER_RE.sub(" ", raw).strip()
        if cleaned:
            pages.append({"page_number": i, "text": cleaned})

    logger.info("Extracted %d non-empty pages from %s", len(pages), path.name)
    return pages


def extract_dubai_metadata(text: str) -> dict:
    """Extract Dubai Building Code Part and clause metadata from chunk text.

    The chunk text is word-joined so line structure is lost.
    Scans inline patterns for Part letter and clause numbers.
    Returns metadata about the most specific structural element found.
    """
    metadata: dict = {}

    # Detect Part
    part_matches = list(_PART_RE.finditer(text))
    if part_matches:
        m = part_matches[0]
        letter = m.group(1).upper()
        metadata["part_letter"] = letter
        raw_name = m.group(2).strip().title() if m.group(2) else ""
        metadata["part_name"] = raw_name or _PART_NAME_MAP.get(letter, "")
    else:
        # Fallback: infer Part letter from the first clause found
        first_clause = _CLAUSE_RE.search(text)
        if first_clause:
            letter = first_clause.group(1).upper()
            metadata["part_letter"] = letter
            metadata["part_name"] = _PART_NAME_MAP.get(letter, "")

    # Find all clause numbers in the chunk — use the most specific (deepest) one
    clause_matches = list(_CLAUSE_RE.finditer(text))
    if clause_matches:
        # Pick the match with the most dot-separated parts (most specific)
        best = max(clause_matches, key=lambda m: m.group(0).count("."))
        clause_number = best.group(0)  # e.g. "B.4.3"
        metadata["clause_number"] = clause_number

        # Ensure part_letter is consistent with the clause
        if "part_letter" not in metadata:
            metadata["part_letter"] = best.group(1).upper()

        # Try to extract the clause title (words immediately after the clause number)
        pos = best.end()
        snippet = text[pos : pos + 120].strip()
        title_m = re.match(r"([A-Z][A-Za-z0-9 ,\-&/()'\"]{2,80}?)(?=[A-Z]\.\d|\s{2,}|\Z)", snippet)
        if title_m:
            metadata["clause_title"] = title_m.group(1).strip()

        # Build hierarchy path
        part_letter = metadata.get("part_letter", best.group(1).upper())
        part_name = metadata.get("part_name", _PART_NAME_MAP.get(part_letter, ""))
        metadata["hierarchy_path"] = (
            f"Part {part_letter} ({part_name}) > {clause_number}"
        )
    elif "part_letter" in metadata:
        pl = metadata["part_letter"]
        pn = metadata.get("part_name", _PART_NAME_MAP.get(pl, ""))
        metadata["hierarchy_path"] = f"Part {pl} ({pn})"

    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ingest Dubai Building Code 2021 text file into Qdrant"
    )
    parser.add_argument(
        "--txt",
        required=True,
        help="Path to the Dubai Building Code structured text file",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=500,
        help="Chunk size in words (default: 500)",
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

    # 1. Extract pages from the structured text file
    logger.info("Reading text file: %s", args.txt)
    pages = extract_pages_from_txt(args.txt)

    if not pages:
        logger.error("No content extracted from '%s'.", args.txt)
        sys.exit(1)

    logger.info("Extracted %d pages", len(pages))

    # 2. Chunk with Dubai Building Code metadata extractor
    logger.info(
        "Chunking (chunk_size=%d, overlap=%d)",
        args.chunk_size,
        args.chunk_overlap,
    )
    chunks = chunk_pages(
        pages,
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        metadata_extractor=extract_dubai_metadata,
    )
    logger.info("Total chunks: %d", len(chunks))

    # Log metadata coverage
    with_clause = sum(1 for c in chunks if c.metadata.get("clause_number"))
    with_part = sum(1 for c in chunks if c.metadata.get("part_letter"))
    logger.info(
        "Metadata coverage — with_part: %d/%d, with_clause: %d/%d",
        with_part, len(chunks), with_clause, len(chunks),
    )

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
        for field_name in ("part_letter", "clause_number"):
            client.create_payload_index(
                collection_name=COLLECTION_NAME,
                field_name=field_name,
                field_schema=PayloadSchemaType.KEYWORD,
            )
        logger.info("Created keyword indexes on: part_letter, clause_number")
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
                "source": "Dubai Building Code 2021",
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
