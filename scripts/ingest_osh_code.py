"""Ingest OSH Code 2020 PDF into Qdrant.

The PDF has a native text layer (122 pages, Indian Gazette format).
No OCR required. Two-column gazette layout with Hindi text mixed in.

Usage:
    cd /var/www/html/Document_AI
    python -m scripts.ingest_osh_code \\
        --pdf "OSH Code Processed.pdf"

    # Force recreate the collection:
    python -m scripts.ingest_osh_code \\
        --pdf "OSH Code Processed.pdf" --recreate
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

COLLECTION_NAME = "osh_code"

# ---------------------------------------------------------------------------
# OSH Code 2020 structure:
#   Chapters I–XIV using Roman numerals
#   Chapter XI subdivided into Parts I–VIII (sector-specific)
#   Sections numbered 1–136 (bare integer, e.g. "25. (1) Every employer...")
#   Sub-sections: (1), (2), ... | Clauses: (a), (b), ...
# ---------------------------------------------------------------------------

_CHAPTER_RE = re.compile(
    r"\bCHAPTER\s+([IVXLC]+)\b",
    re.IGNORECASE,
)

_PART_RE = re.compile(
    r"\bPART\s+([IVXLC]+)\b",
    re.IGNORECASE,
)

# Section number: bare integer followed by ". " then "(" or uppercase
# In word-joined text this appears as "25. (1)" or "25. Every"
_SECTION_RE = re.compile(
    r"\b(\d{1,3})\.\s+(?=\(|\bEvery\b|\bNo\b|\bWhere\b|\bThe\b|\bFor\b|\bIn\b|\bAny\b|\bIf\b|\bSubject\b|\bIt\b|\bA\b|\bNothing\b)",
)

# Schedule patterns
_SCHEDULE_RE = re.compile(
    r"\bSCHEDULE\s+([IVXLC]+|I{1,3}|IV|V)\b",
    re.IGNORECASE,
)

_CHAPTER_NAME_MAP = {
    "I":    "Preliminary",
    "II":   "Registration of Establishments",
    "III":  "Duties of Employers, Employees and Designers",
    "IV":   "Health, Safety and Working Conditions",
    "V":    "Welfare Provisions",
    "VI":   "Working Hours and Annual Leave with Wages",
    "VII":  "Employment of Women",
    "VIII": "Employment of Adolescents",
    "IX":   "Contract Labour",
    "X":    "Inter-State Migrant Workers",
    "XI":   "Special Provisions by Sector",
    "XII":  "Offences and Penalties",
    "XIII": "Social Security Fund",
    "XIV":  "Miscellaneous",
}

_PART_NAME_MAP = {
    "I":    "Contract Labour",
    "II":   "Inter-State Migrant Workers",
    "III":  "Audio-Visual Workers",
    "IV":   "Mines",
    "V":    "Beedi and Cigar Workers",
    "VI":   "Building and Construction Workers",
    "VII":  "Factories",
    "VIII": "Plantation Workers",
}

# Map section numbers to their chapter (built from public OSH Code structure)
_SECTION_CHAPTER_MAP: dict[str, str] = {}


def _build_section_chapter_map() -> None:
    """Pre-populate section → chapter mapping for metadata enrichment."""
    ranges = [
        ("I",    1, 2),
        ("II",   3, 12),
        ("III",  13, 15),
        ("IV",   16, 43),
        ("V",    44, 53),
        ("VI",   54, 80),
        ("VII",  81, 84),
        ("VIII", 85, 88),
        ("IX",   89, 107),
        ("X",    108, 117),
        ("XI",   118, 133),
        ("XII",  134, 135),
        ("XIII", 136, 136),
        ("XIV",  137, 140),
    ]
    for roman, start, end in ranges:
        for sec in range(start, end + 1):
            _SECTION_CHAPTER_MAP[str(sec)] = roman


_build_section_chapter_map()


def _roman_to_int(roman: str) -> int:
    """Convert Roman numeral to integer."""
    vals = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
    result, prev = 0, 0
    for ch in reversed(roman.upper()):
        val = vals.get(ch, 0)
        result += val if val >= prev else -val
        prev = val
    return result


def _filter_hindi(text: str) -> str:
    """Remove Devanagari script characters (Hindi) from text."""
    return re.sub(r"[\u0900-\u097F\uA8E0-\uA8FF\u1CD0-\u1CFF]+", " ", text)


def extract_osh_metadata(text: str) -> dict:
    """Extract OSH Code chapter and section metadata from chunk text.

    The chunk text is word-joined so line structure is lost.
    Scans for CHAPTER Roman-numeral patterns and section number patterns.
    """
    metadata: dict = {}

    # Filter Hindi chars for cleaner pattern matching
    clean = _filter_hindi(text)

    # Detect Chapter
    chapter_matches = list(_CHAPTER_RE.finditer(clean))
    if chapter_matches:
        roman = chapter_matches[0].group(1).upper()
        metadata["chapter_number"] = roman
        metadata["chapter_title"] = _CHAPTER_NAME_MAP.get(roman, "")

    # Detect Part (Chapter XI sub-parts)
    part_matches = list(_PART_RE.finditer(clean))
    if part_matches:
        part_roman = part_matches[0].group(1).upper()
        # Only tag as part if it looks like Chapter XI sector part
        if part_roman in _PART_NAME_MAP:
            metadata["part_number"] = part_roman
            metadata["part_title"] = _PART_NAME_MAP[part_roman]

    # Detect Schedule
    sched_matches = list(_SCHEDULE_RE.finditer(clean))
    if sched_matches:
        metadata["schedule_number"] = sched_matches[0].group(1).upper()
        metadata["content_type"] = "schedule"
    else:
        metadata["content_type"] = "section"

    # Detect section numbers — use the first one found in the chunk
    section_matches = list(_SECTION_RE.finditer(clean))
    if section_matches:
        # Use the first section number in the chunk as the anchor
        sec_num = section_matches[0].group(1)
        metadata["section_number"] = sec_num

        # Enrich chapter from section map if not already detected
        if "chapter_number" not in metadata and sec_num in _SECTION_CHAPTER_MAP:
            roman = _SECTION_CHAPTER_MAP[sec_num]
            metadata["chapter_number"] = roman
            metadata["chapter_title"] = _CHAPTER_NAME_MAP.get(roman, "")

    # Build hierarchy path
    if "chapter_number" in metadata:
        ch = metadata["chapter_number"]
        ch_name = metadata.get("chapter_title", "")
        path = f"Chapter {ch} ({ch_name})"
        if "part_number" in metadata:
            pn = metadata["part_number"]
            pt = metadata.get("part_title", "")
            path += f" > Part {pn} ({pt})"
        if "section_number" in metadata:
            path += f" > Section {metadata['section_number']}"
        metadata["hierarchy_path"] = path

    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ingest OSH Code 2020 PDF into Qdrant"
    )
    parser.add_argument(
        "--pdf",
        required=True,
        help="Path to the OSH Code Processed PDF file",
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

    # 1. Extract text from PDF
    logger.info("Extracting text from: %s", args.pdf)
    pages = extract_pages(args.pdf)

    if not pages:
        logger.error("No text extracted from '%s'.", args.pdf)
        sys.exit(1)

    logger.info("Extracted %d pages with text", len(pages))

    # 2. Chunk with OSH metadata extractor
    logger.info(
        "Chunking (chunk_size=%d, overlap=%d)",
        args.chunk_size,
        args.chunk_overlap,
    )
    chunks = chunk_pages(
        pages,
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        metadata_extractor=extract_osh_metadata,
    )
    logger.info("Total chunks: %d", len(chunks))

    # Log metadata coverage
    with_chapter = sum(1 for c in chunks if c.metadata.get("chapter_number"))
    with_section = sum(1 for c in chunks if c.metadata.get("section_number"))
    logger.info(
        "Metadata coverage — with_chapter: %d/%d, with_section: %d/%d",
        with_chapter, len(chunks), with_section, len(chunks),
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
        for field_name in ("chapter_number", "section_number", "part_number"):
            client.create_payload_index(
                collection_name=COLLECTION_NAME,
                field_name=field_name,
                field_schema=PayloadSchemaType.KEYWORD,
            )
        logger.info(
            "Created keyword indexes on: chapter_number, section_number, part_number"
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
                "source": "Occupational Safety, Health and Working Conditions Code, 2020",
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
