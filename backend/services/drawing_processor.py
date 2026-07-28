"""Drawing / PDF processing pipeline for submittal review.

Extracts text, tables, and generates vision analysis for uploaded PDF files.
Results are cached as JSON for subsequent agent queries.
"""

from __future__ import annotations

import base64
import json
import logging
import re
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
    regions: list[dict] = field(default_factory=list)      # [{id, page, region_kind, bbox_pt, ...}]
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


# ---------------------------------------------------------------------------
# Region extraction — derives bounding boxes from actual PyMuPDF text blocks
# ---------------------------------------------------------------------------

_RE_FIRE = re.compile(
    r'\b(F\.H\.C|FIRE\s+EXIT|FIRE\s+DOOR|PRESSURISATION\s+SHAFT|SMOKE\s+SHAFT|SPRINKLER)\b', re.I
)
_RE_PARKING = re.compile(
    r'\b(P\d{2}|CP\d{2}|CAR\s+PARK(?:ING)?|MOTORCYCLE|BICYCLE\s+PARK(?:ING)?)\b', re.I
)
_RE_LEVEL = re.compile(
    r'[+-]\d+\.\d{2,3}\s*(?:F\.?F\.?L\.?|D\.?M\.?D\.?|S\.?F\.?L\.?|SSL|F\.L\.)', re.I
)
_RE_ROOM = re.compile(
    r'\b(ROOM|SUITE|OFFICE|STORE(?:ROOM)?|TOILET|WC|PANTRY|LOBBY|CAFE|GYM|POOL|PLANT\s+ROOM|'
    r'KITCHEN|RECEPTION|BATHROOM|BEDROOM|LOUNGE|CORRIDOR|MEETING|CONFERENCE|SERVER)\b', re.I
)
_RE_REFERENCE = re.compile(
    r'\b(DRAWING\s+NO|DWG\.?\s*NO|REVISION|PROJECT\s+NO|SCALE|DRAWN\s+BY|CHECKED\s+BY|'
    r'LEGEND|SCHEDULE|TITLE\s+BLOCK|NOTES?|ABBREVIATION|KEY\s+PLAN)\b', re.I
)
_EXPAND_PCT = 0.02  # 2% of shorter side


def _classify_block(text: str) -> str | None:
    if _RE_REFERENCE.search(text):
        return "reference"
    if _RE_FIRE.search(text):
        return "extraction"
    if _RE_PARKING.search(text):
        return "extraction"
    if _RE_LEVEL.search(text):
        return "extraction"
    if _RE_ROOM.search(text):
        return "extraction"
    return None


def _union_bbox(bboxes: list[list[float]]) -> list[float]:
    x0 = min(b[0] for b in bboxes)
    y0 = min(b[1] for b in bboxes)
    x1 = max(b[2] for b in bboxes)
    y1 = max(b[3] for b in bboxes)
    return [x0, y0, x1, y1]


def _expand_bbox(bbox: list[float], page_w: float, page_h: float) -> list[float]:
    pad = _EXPAND_PCT * min(page_w, page_h)
    x0, y0, x1, y1 = bbox
    return [
        max(0.0, x0 - pad),
        max(0.0, y0 - pad),
        min(page_w, x1 + pad),
        min(page_h, y1 + pad),
    ]


def _region_label(kind: str, blocks: list[dict]) -> tuple[str, str]:
    sample = "; ".join(b["text"][:50] for b in blocks[:3])
    if kind == "reference":
        return "Title / Reference Area", f"Contains title block or reference data: {sample}"
    texts = " ".join(b["text"] for b in blocks)
    if _RE_FIRE.search(texts):
        fhc = len(re.findall(r"F\.H\.C", texts, re.I))
        exits = len(re.findall(r"FIRE\s+EXIT", texts, re.I))
        parts = []
        if fhc:
            parts.append(f"{fhc} FHC")
        if exits:
            parts.append(f"{exits} fire exit")
        return "Fire Safety Elements", f"Fire safety labels: {', '.join(parts) or sample}"
    if _RE_PARKING.search(texts):
        return "Parking Zone", f"Parking labels detected: {sample}"
    if _RE_LEVEL.search(texts):
        return "Floor Level Annotations", f"Level datums found: {sample}"
    return "Extraction Zone", f"Extracted elements: {sample}"


def extract_page_blocks(page: "fitz.Page") -> tuple[list[dict], float, float, int]:
    """Extract text blocks with bounding boxes from a PyMuPDF page.

    PyMuPDF uses top-left origin with y downward — matches the display
    coordinate system (and Syncfusion's annotation coordinate system) directly.
    No Y-flip needed.

    Returns (blocks, page_width_pt, page_height_pt, rotation_deg).
    """
    bounds = page.bound()  # post-rotation bounding rect
    W, H = bounds.width, bounds.height
    rotation = page.rotation
    blocks: list[dict] = []
    page_dict = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)
    for bi, block in enumerate(page_dict.get("blocks", [])):
        if block.get("type") != 0:  # skip image blocks
            continue
        x0, y0, x1, y1 = block["bbox"]
        text_parts = []
        max_font = 0.0
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                t = span.get("text", "").strip()
                if t:
                    text_parts.append(t)
                if span.get("size", 0) > max_font:
                    max_font = span["size"]
        text = " ".join(text_parts).strip()
        if len(text) < 2:
            continue
        blocks.append({
            "id": f"pg{page.number + 1}_blk{bi}",
            "page": page.number + 1,
            "text": text,
            "bbox_pt": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)],
            "bbox_norm": [
                round(x0 / W, 4), round(y0 / H, 4),
                round(x1 / W, 4), round(y1 / H, 4),
            ],
            "font_size": round(max_font, 1),
        })
    return blocks, W, H, rotation


def build_regions(
    blocks: list[dict],
    page_w: float,
    page_h: float,
    page_num: int,
    rotation: int,
) -> list[dict]:
    """Group classified text blocks into functional region annotations.

    Proximity rule: blocks within 80pt vertically of an existing group's bbox
    are merged into that group. Groups are split by region_kind so parking
    blocks never merge with fire-safety blocks.
    """
    # Classify each block
    classified: list[tuple[str, dict]] = []
    for block in blocks:
        kind = _classify_block(block["text"])
        if kind:
            classified.append((kind, block))

    if not classified:
        return []

    # Group by kind + vertical proximity
    groups: list[tuple[str, list[dict]]] = []  # [(kind, [blocks])]
    for kind, block in classified:
        bx = block["bbox_pt"]
        merged = False
        for gkind, gblocks in groups:
            if gkind != kind:
                continue
            gbbox = _union_bbox([b["bbox_pt"] for b in gblocks])
            # Merge if vertical gap < 80pt
            if bx[1] <= gbbox[3] + 80 and bx[3] >= gbbox[1] - 80:
                gblocks.append(block)
                merged = True
                break
        if not merged:
            groups.append((kind, [block]))

    regions: list[dict] = []
    for kind, gblocks in groups:
        raw_bbox = _union_bbox([b["bbox_pt"] for b in gblocks])
        exp_bbox = _expand_bbox(raw_bbox, page_w, page_h)
        label, summary = _region_label(kind, gblocks)
        regions.append({
            "id": str(uuid.uuid4())[:12],
            "page": page_num,
            "region_kind": kind,
            "label": label,
            "summary": summary,
            "member_ids": [b["id"] for b in gblocks],
            "anchor_type": "direct",
            "confidence": 0.75,
            "not_covered": "Covers text block extents only; vector geometry (walls, dimension lines, graphic symbols) not included",
            "bbox_pt": [round(v, 2) for v in exp_bbox],
            "bbox_norm": [
                round(exp_bbox[0] / page_w, 4),
                round(exp_bbox[1] / page_h, 4),
                round(exp_bbox[2] / page_w, 4),
                round(exp_bbox[3] / page_h, 4),
            ],
            "page_width_pt": round(page_w, 2),
            "page_height_pt": round(page_h, 2),
            "page_rotation_deg": rotation,
            "coords_are_post_rotation": True,
        })
    return regions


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

        # 1b. Extract text blocks with bboxes → build regions
        all_regions: list[dict] = []
        doc_regions = fitz.open(str(file_path))
        for pg in doc_regions:
            pg_blocks, pw, ph, rot = extract_page_blocks(pg)
            pg_regions = build_regions(pg_blocks, pw, ph, pg.number + 1, rot)
            all_regions.extend(pg_regions)
        doc_regions.close()
        logger.info("Built %d extraction regions", len(all_regions))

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
            regions=all_regions,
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
