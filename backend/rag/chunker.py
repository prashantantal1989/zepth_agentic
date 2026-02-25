"""PDF-to-chunks pipeline — shared by all RAG agent ingestion scripts.

Each RAG agent provides its own metadata_extractor callback to parse
domain-specific structure (e.g., FIDIC clause numbers).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import fitz  # PyMuPDF

logger = logging.getLogger(__name__)


@dataclass
class Chunk:
    """A single text chunk with positional and domain metadata."""

    text: str
    chunk_index: int
    page_start: int
    page_end: int
    metadata: dict = field(default_factory=dict)


def extract_pages(pdf_path: str | Path) -> list[dict]:
    """Extract text from each page of a PDF.

    Returns:
        List of dicts with keys: page_number (1-based), text.
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    pages: list[dict] = []
    doc = fitz.open(str(pdf_path))
    for i, page in enumerate(doc):
        text = page.get_text()
        if text.strip():
            pages.append({"page_number": i + 1, "text": text})
    doc.close()

    logger.info("Extracted %d non-empty pages from %s", len(pages), pdf_path.name)
    return pages


def chunk_pages(
    pages: list[dict],
    chunk_size: int = 600,
    chunk_overlap: int = 80,
    metadata_extractor: Callable[[str], dict] | None = None,
) -> list[Chunk]:
    """Split extracted pages into overlapping text chunks.

    Args:
        pages: Output of extract_pages().
        chunk_size: Target chunk size in words.
        chunk_overlap: Overlap in words between consecutive chunks.
        metadata_extractor: Optional callback that receives chunk text and
            returns a dict of domain-specific metadata (e.g., clause numbers).

    Returns:
        Ordered list of Chunk objects.
    """
    # Build a flat list of (word, page_number) pairs
    word_page_pairs: list[tuple[str, int]] = []
    for page in pages:
        words = page["text"].split()
        for w in words:
            word_page_pairs.append((w, page["page_number"]))

    chunks: list[Chunk] = []
    idx = 0
    chunk_index = 0
    step = max(chunk_size - chunk_overlap, 1)

    while idx < len(word_page_pairs):
        window = word_page_pairs[idx : idx + chunk_size]
        text = " ".join(w for w, _ in window)
        page_start = window[0][1]
        page_end = window[-1][1]

        metadata = {}
        if metadata_extractor:
            metadata = metadata_extractor(text)

        chunks.append(
            Chunk(
                text=text,
                chunk_index=chunk_index,
                page_start=page_start,
                page_end=page_end,
                metadata=metadata,
            )
        )
        chunk_index += 1
        idx += step

    logger.info(
        "Created %d chunks (size=%d, overlap=%d) from %d pages",
        len(chunks), chunk_size, chunk_overlap, len(pages),
    )
    return chunks
