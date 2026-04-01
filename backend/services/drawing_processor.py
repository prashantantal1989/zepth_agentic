"""Drawing / PDF processing pipeline for submittal review.

Extracts text, tables, and generates vision analysis for uploaded PDF files.
Results are cached as JSON for subsequent agent queries.
"""

from __future__ import annotations

import base64
import json
import logging
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF

from backend.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class ProcessingResult:
    """Structured result of processing an uploaded drawing/document."""

    upload_id: str
    filename: str
    file_type: str  # "pdf"
    page_count: int
    text_pages: list[dict] = field(default_factory=list)  # [{page, text}]
    tables: list[dict] = field(default_factory=list)       # [{page, table}]
    vision_analyses: list[dict] = field(default_factory=list)  # [{page, analysis}]
    processing_time_ms: int = 0
    status: str = "completed"
    error: str | None = None


def generate_upload_id() -> str:
    """Generate a unique upload ID."""
    return str(uuid.uuid4())[:12]


def get_upload_dir(upload_id: str) -> Path:
    """Get the upload directory path for a given upload_id."""
    settings = get_settings()
    base_dir = Path(settings.upload_dir)
    if not base_dir.is_absolute():
        base_dir = Path(__file__).resolve().parent.parent.parent / base_dir
    upload_dir = base_dir / upload_id
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


def extract_pdf_text(file_path: str | Path) -> list[dict]:
    """Extract text from each page of a PDF using PyMuPDF.

    Returns a list of dicts: [{page: 1, text: "..."}, ...]
    """
    pages = []
    doc = fitz.open(str(file_path))
    for i, page in enumerate(doc):
        text = page.get_text()
        pages.append({"page": i + 1, "text": text.strip()})
    doc.close()
    return pages


def extract_pdf_tables(file_path: str | Path) -> list[dict]:
    """Extract tables from PDF using pdfplumber.

    Returns a list of dicts: [{page: 1, table: [[...], ...]}, ...]
    """
    tables = []
    try:
        import pdfplumber

        with pdfplumber.open(str(file_path)) as pdf:
            for i, page in enumerate(pdf.pages):
                page_tables = page.extract_tables()
                for table in page_tables:
                    if table and len(table) > 1:  # Skip empty/single-row tables
                        tables.append({"page": i + 1, "table": table})
    except ImportError:
        logger.warning("pdfplumber not installed, skipping table extraction")
    except Exception as e:
        logger.warning("Table extraction failed: %s", e)
    return tables


def pdf_pages_to_images(
    file_path: str | Path,
    output_dir: Path,
    dpi: int = 150,
    max_pages: int | None = None,
) -> list[str]:
    """Convert pages of a PDF to PNG images using PyMuPDF.

    Args:
        max_pages: If set, only convert the first N pages (default: all pages).
    Returns list of image file paths.
    """
    image_paths = []
    doc = fitz.open(str(file_path))
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)

    pages_to_convert = len(doc) if max_pages is None else min(max_pages, len(doc))
    for i in range(pages_to_convert):
        page = doc[i]
        pix = page.get_pixmap(matrix=matrix)
        img_path = output_dir / f"page_{i + 1}.png"
        pix.save(str(img_path))
        image_paths.append(str(img_path))

    doc.close()
    return image_paths


def analyze_page_with_vision(image_path: str, openai_client: Any, page_num: int) -> dict:
    """Analyze a single drawing page image using GPT-4o Vision.

    Returns structured analysis of the page content.
    """
    with open(image_path, "rb") as f:
        image_data = base64.b64encode(f.read()).decode("utf-8")

    prompt = """Analyze this construction drawing/document page. Extract and report:

1. **Page Type**: Is this a title block/cover sheet, floor plan, MEP layout, detail drawing, schedule, or specification page?
2. **Key Information**: Drawing number, revision, date, scale, project name if visible
3. **Room/Space Labels**: List any room names with their areas/dimensions
4. **Equipment/Systems**: List any mechanical, electrical, or plumbing equipment shown
5. **Annotations/Notes**: Important notes, legends, or specifications written on the drawing
6. **Dimensions**: Key dimensions mentioned
7. **Standards Referenced**: Any codes or standards mentioned (NFPA, ASTM, UL, etc.)
8. **Issues/Observations**: Anything that appears incomplete, inconsistent, or noteworthy

Be specific and factual. Only report what you can actually see in the image."""

    try:
        response = openai_client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{image_data}",
                                "detail": "high",
                            },
                        },
                    ],
                }
            ],
            max_tokens=2000,
        )
        analysis = response.choices[0].message.content
        return {"page": page_num, "analysis": analysis}
    except Exception as e:
        logger.error("Vision analysis failed for page %d: %s", page_num, e)
        return {"page": page_num, "analysis": f"Vision analysis failed: {e}", "error": True}


def process_upload(file_path: str | Path, upload_id: str) -> ProcessingResult:
    """Main processing pipeline for an uploaded file.

    1. Extract text from all pages (PyMuPDF)
    2. Extract tables (pdfplumber)
    3. Convert pages to images
    4. Run GPT-4o Vision analysis on each page
    5. Cache result as JSON
    """
    start_time = time.time()
    file_path = Path(file_path)
    filename = file_path.name
    settings = get_settings()
    upload_dir = get_upload_dir(upload_id)

    logger.info("Processing upload %s: %s", upload_id, filename)

    try:
        # 1. Extract text
        logger.info("Extracting text from %s", filename)
        text_pages = extract_pdf_text(file_path)
        page_count = len(text_pages)
        logger.info("Extracted text from %d pages", page_count)

        # 2. Extract tables
        logger.info("Extracting tables from %s", filename)
        tables = extract_pdf_tables(file_path)
        logger.info("Extracted %d tables", len(tables))

        # 3. Convert to images for vision (only convert the pages we'll actually analyse)
        max_vision_pages = min(page_count, 10)
        logger.info("Converting first %d pages to images (dpi=%d)", max_vision_pages, settings.vision_dpi)
        image_paths = pdf_pages_to_images(file_path, upload_dir, dpi=settings.vision_dpi, max_pages=max_vision_pages)
        logger.info("Generated %d page images", len(image_paths))

        # 4. Run vision analysis
        vision_analyses = []
        if image_paths:
            logger.info("Running vision analysis on %d pages", max_vision_pages)
            from openai import OpenAI
            openai_client = OpenAI(api_key=settings.openai_api_key)

            for i in range(max_vision_pages):
                logger.info("Analyzing page %d/%d with vision", i + 1, max_vision_pages)
                analysis = analyze_page_with_vision(image_paths[i], openai_client, i + 1)
                vision_analyses.append(analysis)

        elapsed_ms = int((time.time() - start_time) * 1000)

        result = ProcessingResult(
            upload_id=upload_id,
            filename=filename,
            file_type="pdf",
            page_count=page_count,
            text_pages=text_pages,
            tables=tables,
            vision_analyses=vision_analyses,
            processing_time_ms=elapsed_ms,
            status="completed",
        )

        # 5. Cache result as JSON
        result_path = upload_dir / "result.json"
        with open(result_path, "w") as f:
            json.dump(asdict(result), f, indent=2, default=str)
        logger.info("Processing complete in %dms. Cached at %s", elapsed_ms, result_path)

        return result

    except Exception as e:
        elapsed_ms = int((time.time() - start_time) * 1000)
        logger.exception("Processing failed for upload %s", upload_id)
        result = ProcessingResult(
            upload_id=upload_id,
            filename=filename,
            file_type="pdf",
            page_count=0,
            processing_time_ms=elapsed_ms,
            status="failed",
            error=str(e),
        )
        result_path = upload_dir / "result.json"
        with open(result_path, "w") as f:
            json.dump(asdict(result), f, indent=2, default=str)
        return result


def load_processing_result(upload_id: str) -> dict | None:
    """Load a cached processing result by upload_id.

    Returns the result dict or None if not found.
    """
    upload_dir = get_upload_dir(upload_id)
    result_path = upload_dir / "result.json"
    if not result_path.exists():
        return None
    with open(result_path) as f:
        return json.load(f)


def build_review_context(result: dict) -> str:
    """Build a formatted context string from processing results for LLM review.

    Combines text extraction, table data, and vision analysis into a single
    context string suitable for stuffing into an LLM prompt.
    """
    parts = []

    parts.append(f"# Uploaded Document: {result['filename']}")
    parts.append(f"Pages: {result['page_count']}, File type: {result['file_type']}")
    parts.append("")

    # Text content
    parts.append("## Extracted Text Content")
    for page_data in result.get("text_pages", []):
        text = page_data.get("text", "").strip()
        if text:
            parts.append(f"\n### Page {page_data['page']}")
            parts.append(text)

    # Tables
    if result.get("tables"):
        parts.append("\n## Extracted Tables")
        for table_data in result["tables"]:
            parts.append(f"\n### Table on Page {table_data['page']}")
            table = table_data.get("table", [])
            for row in table:
                parts.append(" | ".join(str(cell or "") for cell in row))

    # Vision analyses
    if result.get("vision_analyses"):
        parts.append("\n## Vision Analysis (GPT-4o)")
        for va in result["vision_analyses"]:
            parts.append(f"\n### Page {va['page']} Analysis")
            parts.append(va.get("analysis", "No analysis available"))

    return "\n".join(parts)
