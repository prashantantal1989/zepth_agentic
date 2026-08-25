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


def image_to_pdf(image_path: Path, upload_dir: Path) -> Path:
    """Wrap a raster image (PNG/JPG) in a single-page PDF using PyMuPDF.

    Returns the path of the generated PDF file (same stem, .pdf suffix).
    The original image file is kept alongside it.
    """
    from PIL import Image as _PILImage

    img = _PILImage.open(str(image_path))
    img_w, img_h = img.size  # pixels — treat as points (1 pt per pixel)
    pt_w, pt_h = float(img_w), float(img_h)

    doc = fitz.open()
    page = doc.new_page(width=pt_w, height=pt_h)
    page.insert_image(fitz.Rect(0, 0, pt_w, pt_h), filename=str(image_path))
    pdf_path = upload_dir / (image_path.stem + ".pdf")
    doc.save(str(pdf_path))
    doc.close()
    logger.info("[DRAWING-PROCESSOR] Converted image %s → %s (%dx%d px)", image_path.name, pdf_path.name, img_w, img_h)
    return pdf_path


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


def extract_pdf_tables(file_path: str | Path, timeout: int = 20) -> list[dict]:
    """Extract tables from PDF using pdfplumber.

    Returns a list of dicts: [{page: 1, table: [[...], ...]}, ...]
    Uses a subprocess with timeout to prevent hanging on complex construction
    drawings. A subprocess (not thread) is used so it can be killed on timeout
    instead of leaving a zombie thread consuming CPU.
    """
    import multiprocessing

    def _extract(queue):
        try:
            import pdfplumber
            tables = []
            with pdfplumber.open(str(file_path)) as pdf:
                for i, page in enumerate(pdf.pages):
                    page_tables = page.extract_tables()
                    for table in page_tables:
                        if table and len(table) > 1:
                            tables.append({"page": i + 1, "table": table})
            queue.put(tables)
        except Exception as e:
            queue.put(e)

    try:
        queue = multiprocessing.Queue()
        proc = multiprocessing.Process(target=_extract, args=(queue,), daemon=True)
        proc.start()
        proc.join(timeout=timeout)
        if proc.is_alive():
            proc.kill()
            proc.join(timeout=5)
            logger.warning("Table extraction timed out after %ds for %s — skipping tables", timeout, file_path)
            return []
        if queue.empty():
            return []
        result = queue.get_nowait()
        if isinstance(result, Exception):
            logger.warning("Table extraction failed: %s", result)
            return []
        return result
    except ImportError:
        logger.warning("pdfplumber not installed, skipping table extraction")
        return []
    except Exception as e:
        logger.warning("Table extraction failed: %s", e)
        return []


# ---------------------------------------------------------------------------
# Region extraction — derives bounding boxes from actual PyMuPDF text blocks
# ---------------------------------------------------------------------------

_RE_FIRE = re.compile(
    r'\b(F\.H\.C|FIRE\s+EXIT|FIRE\s+DOOR|PRESSURISATION\s+SHAFT|SMOKE\s+SHAFT|SPRINKLER)\b', re.I
)
_RE_PARKING = re.compile(
    r'\b(P\d{2}|CP\d{2}|CAR\s+PARK(?:ING)?|MOTORCYCLE|BICYCLE\s+PARK(?:ING)?|PARKING|POD\s+PARK(?:ING)?)\b', re.I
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


def detect_raster_pages(pdf_path: str | Path) -> list[int]:
    """Return 0-indexed page numbers where text extraction yields < 50 chars.

    These are scanned/image-only pages that need OCR for anchor resolution.
    """
    doc = fitz.open(str(pdf_path))
    raster = [i for i, p in enumerate(doc) if len(p.get_text().strip()) < 50]
    doc.close()
    return raster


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


_RE_STALL_NUM = re.compile(r'^\s*(\d{1,2})\s*$')  # standalone 1-2 digit numbers like "01", "7", "22"


def detect_parking_stall_zones(
    blocks: list[dict],
    page_w: float,
    page_h: float,
    page_num: int,
    page_rot: int,
    min_stalls: int = 4,
    proximity_pt: float = 350.0,
) -> list[dict]:
    """Detect car parking zones by finding clusters of sequential stall numbers.

    Looks for text blocks that are standalone 1-2 digit integers (01, 02...22),
    clusters them by spatial proximity, checks sequentiality, and returns a
    region dict for each cluster with an expanded bbox covering the stall area.

    proximity_pt=350 because stalls arranged vertically can be 150-200pt apart each
    and we want the cluster to grow transitively across the full column.
    """
    stall_blocks: list[tuple[int, dict]] = []
    for b in blocks:
        m = _RE_STALL_NUM.match(b["text"])
        if m:
            num = int(m.group(1))
            if 1 <= num <= 60:
                stall_blocks.append((num, b))

    logger.debug("[STALL-DETECT] Found %d candidate stall-number blocks: %s",
                 len(stall_blocks), [b["text"] for _, b in stall_blocks[:20]])
    if len(stall_blocks) < min_stalls:
        return []

    # Cluster by centroid proximity to EXISTING cluster bbox (transitive growth)
    clusters: list[list[tuple[int, dict]]] = []
    for num, b in sorted(stall_blocks, key=lambda x: x[0]):
        bbox = b["bbox_pt"]
        cx = (bbox[0] + bbox[2]) / 2
        cy = (bbox[1] + bbox[3]) / 2
        placed = False
        for cluster in clusters:
            # Check against the current union bbox of the cluster, not just members
            cbbox = _union_bbox([cb["bbox_pt"] for _, cb in cluster])
            ccx = (cbbox[0] + cbbox[2]) / 2
            ccy = (cbbox[1] + cbbox[3]) / 2
            if abs(cx - ccx) < proximity_pt and abs(cy - ccy) < proximity_pt:
                cluster.append((num, b))
                placed = True
                break
        if not placed:
            clusters.append([(num, b)])

    regions: list[dict] = []
    for cluster in clusters:
        if len(cluster) < min_stalls:
            continue
        nums = sorted(set(n for n, _ in cluster))
        # Relaxed sequentiality: reject only if >50% of gaps are > 5
        if len(nums) > 1:
            gaps = [nums[i + 1] - nums[i] for i in range(len(nums) - 1)]
            if sum(1 for g in gaps if g > 5) > len(gaps) * 0.5:
                continue

        all_bboxes = [b["bbox_pt"] for _, b in cluster]
        raw_bbox = _union_bbox(all_bboxes)
        w = raw_bbox[2] - raw_bbox[0]
        h = raw_bbox[3] - raw_bbox[1]
        # Expand to cover car graphics around the numbers
        pad_x = max(w * 0.5, 60.0)
        pad_y = max(h * 0.15, 40.0)
        exp_bbox = [
            max(0.0, raw_bbox[0] - pad_x),
            max(0.0, raw_bbox[1] - pad_y),
            min(page_w, raw_bbox[2] + pad_x),
            min(page_h, raw_bbox[3] + pad_y),
        ]
        regions.append({
            "id": str(uuid.uuid4())[:12],
            "page": page_num,
            "region_kind": "extraction",
            "label": "Car Parking Zone",
            "summary": f"Car parking zone: stalls {nums[0]}–{nums[-1]} ({len(cluster)} stalls detected)",
            "member_ids": [b["id"] for _, b in cluster],
            "anchor_type": "direct",
            "confidence": 0.82,
            "not_covered": "Box covers stall number positions + 50% expansion; actual lane boundary lines not included",
            "bbox_pt": [round(v, 2) for v in exp_bbox],
            "bbox_norm": [
                round(exp_bbox[0] / page_w, 4),
                round(exp_bbox[1] / page_h, 4),
                round(exp_bbox[2] / page_w, 4),
                round(exp_bbox[3] / page_h, 4),
            ],
            "page_width_pt": round(page_w, 2),
            "page_height_pt": round(page_h, 2),
            "page_rotation_deg": page_rot,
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


_STRUCTURED_EXTRACTION_PROMPT = """You are a structural/architectural engineer reviewing a technical drawing.

Extract ALL visible elements from this drawing page. Return ONLY a valid JSON object — no markdown, no explanation:

{
  "page_type": "floor_plan|beam_detail|column_detail|slab_detail|section|elevation|schedule|rcp|mep|site_plan|other",
  "drawing_number": null,
  "revision": null,
  "date": null,
  "scale": null,
  "project_name": null,
  "spaces": [{"name": "CHILLED WATER PUMP ROOM", "area": "197 sq.mts", "count": 1}],
  "beams": [{"id": "B18", "size": "230x600", "top_bars": "2-20T", "bottom_bars": "2-16T+2-10T", "stirrups": "8T@175c/c", "span": "1100+500+1100", "notes": "SIMILAR to B91"}],
  "columns": [{"id": "C1", "size": "300x600", "bars": "8-20T", "links": "8T@150c/c", "notes": null}],
  "slabs": [{"id": "S1", "thickness": "150", "top_mesh": "T10@200BW", "bottom_mesh": "T10@200BW", "notes": null}],
  "walls": [{"id": "W1", "thickness": "200", "type": "RC|block|partition", "notes": null}],
  "parking": {"car_count": null, "bicycle": false, "van": false, "loading": false, "motorcycle": false},
  "lifts": [{"id": "L1", "type": "passenger|service|firefighting", "capacity": null}],
  "stairs": [{"id": "ST1", "type": "fire_escape|main|service", "width": null}],
  "fire_exits": [{"label": "FE-01", "location": null}],
  "grid_lines": [],
  "levels": [{"label": "+0.510M F.F.L", "datum": "+6.00M D.M.D"}],
  "key_dimensions": [],
  "door_types": [{"id": "D01", "size": "900x2100", "type": "Wooden|Steel|Aluminium", "count": null}],
  "curtain_wall": [{"id": "CW1", "size": "3000x3200", "type": null}],
  "materials": {"concrete_grade": null, "rebar_grade": null, "cover": null},
  "equipment": [{"label": "AHU", "location": null, "size": null}],
  "standards": [],
  "general_notes": [],
  "issues": []
}

Rules:
- Only include fields where you can see data. Use null for unknown values, [] for empty arrays.
- For beams/columns: extract EVERY id visible (B18, B91, C1, C2 etc.) with their sizes.
  Beam labels typically appear as "B15 (230x600)" or "B12 (230x600)" — read the size in parentheses.
  ROTATED TEXT: Vertical beams have labels rotated 90°. Read rotated text carefully.
- For spaces: extract every room label with its area if shown
- key_dimensions: list up to 20 important dimension values visible on the drawing
- Be thorough — extract every label, bar size, stirrup spacing, and specification you can read
- CRITICAL — SIMILAR and MIRROR beam groups: When a detail drawing shows a master beam section
  followed by grouped IDs like "B14,B22,B89:(MIRROR)" or "B20,B87:(SIMILAR)", you MUST create
  a SEPARATE beam entry for EACH grouped ID with the same size as the master beam. Do NOT put
  them only in the notes of the master beam. Example:
    Drawing shows: B13:230x600 / B14,B22,B89,B96:(MIRROR) / B20,B87,B95:(SIMILAR)
    Extract as:
      {"id":"B13","size":"230x600","notes":null},
      {"id":"B14","size":"230x600","notes":"MIRROR of B13"},
      {"id":"B22","size":"230x600","notes":"MIRROR of B13"},
      {"id":"B89","size":"230x600","notes":"MIRROR of B13"},
      {"id":"B96","size":"230x600","notes":"MIRROR of B13"},
      {"id":"B20","size":"230x600","notes":"SIMILAR to B13"},
      {"id":"B87","size":"230x600","notes":"SIMILAR to B13"},
      {"id":"B95","size":"230x600","notes":"SIMILAR to B13"}
  Failing to expand groups means those beam IDs will appear as falsely missing in comparisons.
- FLOOR PLAN SIZE CAUTION: If page_type is "floor_plan", individual beam labels in the layout
  may NOT have cross-section size annotations — instead nearby numbers may be SPAN LENGTHS
  (e.g. 4500, 6000, 8000mm). Rules:
    • Cross-section size: BOTH values must be under 1200mm (e.g. "230x600", "200x450").
    • Span length: second value ≥ 1200mm → do NOT use as size. E.g. "B4: 230×6000" → size=null.
    • If no clear cross-section annotation is directly on that beam label, set size=null.
  Detail drawings (page_type "beam_detail") always have explicit cross-sections — extract freely."""


def tile_image(image_path: Path, output_dir: Path,
               rows: int = 2, cols: int = 2, overlap: float = 0.10) -> list[tuple[Path, int, int]]:
    """Split a large image into overlapping tiles for detailed vision analysis.

    Only use for images exceeding 1400px in any dimension (A1/A0 scale drawings).
    Returns list of (tile_path, x_offset_px, y_offset_px) for coordinate mapping.
    """
    from PIL import Image as _PILImage
    img = _PILImage.open(str(image_path))
    W, H = img.size
    step_w = W / cols
    step_h = H / rows
    pad_w = int(step_w * overlap)
    pad_h = int(step_h * overlap)
    tiles = []
    for r in range(rows):
        for c in range(cols):
            x0 = max(0, int(c * step_w) - pad_w)
            y0 = max(0, int(r * step_h) - pad_h)
            x1 = min(W, int((c + 1) * step_w) + pad_w)
            y1 = min(H, int((r + 1) * step_h) + pad_h)
            tile = img.crop((x0, y0, x1, y1))
            tile_path = output_dir / f"{image_path.stem}_tile_r{r}c{c}.png"
            tile.save(str(tile_path))
            tiles.append((tile_path, x0, y0))
    logger.info("[TILE] Split %s (%dx%d) → %d tiles", image_path.name, W, H, len(tiles))
    return tiles


def analyze_page_with_vision(image_path: str, _unused: Any, page_num: int) -> dict:
    """Analyze a single drawing page using Gemini Vision with structured extraction.

    For large drawings (A0/A1), tiles the image 2×2 and merges results.
    Returns structured JSON analysis of the page content.
    """
    from pathlib import Path as _Path
    import json as _json
    import tempfile as _tempfile
    from PIL import Image as _PILImage

    settings = get_settings()
    img_path = _Path(image_path)
    W, H = _PILImage.open(image_path).size
    use_tiling = W > 1400 or H > 1400

    def _call_gemini(path: str, max_retries: int = 3) -> dict:
        """Send one image to Gemini and return parsed JSON dict (with retry on 5xx)."""
        from google import genai as _genai
        from google.genai import types as _types
        client = _genai.Client(api_key=settings.gemini_api_key)
        with open(path, "rb") as f:
            img_bytes = f.read()
        last_exc = None
        for attempt in range(max_retries):
            try:
                response = client.models.generate_content(
                    model=settings.gemini_vision_model,
                    contents=[
                        _STRUCTURED_EXTRACTION_PROMPT,
                        _types.Part.from_bytes(data=img_bytes, mime_type="image/png"),
                    ],
                )
                raw = (response.text or "").strip()
                # Strip markdown fences if present
                if raw.startswith("```"):
                    raw = raw.split("```")[1]
                    if raw.startswith("json"):
                        raw = raw[4:]
                try:
                    return _json.loads(raw)
                except Exception:
                    return {"_raw": raw}
            except Exception as e:
                last_exc = e
                if attempt < max_retries - 1:
                    wait = 2 ** attempt * 5  # 5s, 10s, 20s
                    logger.warning("Gemini call failed (attempt %d/%d): %s — retrying in %ds",
                                   attempt + 1, max_retries, str(e)[:120], wait)
                    import time as _time
                    _time.sleep(wait)
        return {"_raw": f"Gemini failed after {max_retries} attempts: {last_exc}"}

    try:
        if use_tiling:
            with _tempfile.TemporaryDirectory() as tmp:
                # For very tall drawings (e.g. structural beam plans where H > 2.5×W),
                # use 4 rows so the dense middle section is fully covered.
                # Standard wide drawings (floor plans) use the default 2×2 grid.
                # Rows: 4 for very tall drawings, 2 otherwise
                # Cols: 3 for landscape (W > H*1.2), 2 for portrait/square
                # This gives 6 tiles for A0/A1 landscape floor plans (better beam coverage)
                tile_rows = 4 if H > W * 2.5 else 3
                tile_cols = 4 if W > H * 1.2 else 3
                tiles = tile_image(img_path, _Path(tmp), rows=tile_rows, cols=tile_cols, overlap=0.15)
                merged: dict = {}
                def _item_key(e) -> str:
                    """Return a dedup key for a list item (dict or plain value)."""
                    if isinstance(e, dict):
                        return str(e.get("id") or e.get("name") or e)
                    return str(e)

                # Call Gemini on all tiles in parallel (up to 4 concurrent)
                import concurrent.futures as _cf
                tile_paths = [str(tp) for tp, _, _ in tiles]
                with _cf.ThreadPoolExecutor(max_workers=4) as pool:
                    tile_results = list(pool.map(_call_gemini, tile_paths))

                for tile_result in tile_results:
                    if not isinstance(tile_result, dict):
                        continue
                    for key, val in tile_result.items():
                        if isinstance(val, list):
                            existing = merged.setdefault(key, [])
                            seen_ids = {_item_key(e) for e in existing}
                            for item in val:
                                item_key = _item_key(item)
                                if item_key not in seen_ids:
                                    existing.append(item)
                                    seen_ids.add(item_key)
                        elif val is not None and key not in merged:
                            merged[key] = val
                result = merged
        else:
            result = _call_gemini(image_path)

        analysis = _format_structured_analysis(result)
        return {"page": page_num, "analysis": analysis, "structured": result}
    except Exception as e:
        logger.error("Vision analysis failed for page %d: %s", page_num, e)
        return {"page": page_num, "analysis": f"Vision analysis failed: {e}", "error": True}


def _format_structured_analysis(data: dict) -> str:
    """Convert structured JSON extraction to text compatible with ReviewPipelinePanel.jsx.

    Header names MUST match the VISION_SECTIONS patterns in ReviewPipelinePanel.jsx:
      **Page Type** → type section
      **Key Information** → info section
      **Room Labels** → rooms section (content parsed by parseRoomItems → use "Name: detail")
      **Equipment / Systems** → equipment section (beams, columns, slabs, equip)
      **Doors / Openings** → doors section
      **Dimensions** → dimensions section
      **Standards Referenced** → standards section
      **Annotations / Notes** → notes section
      **Issues / Observations** → issues section
    """
    import json as _json
    if not data or "_raw" in data:
        return data.get("_raw", "No analysis available")

    lines = []

    # ── Page Type ──────────────────────────────────────────────────────────────
    if data.get("page_type"):
        lines.append(f"**Page Type**: {data['page_type']}")

    # ── Key Information ────────────────────────────────────────────────────────
    info_parts = []
    for fname, label in [("drawing_number", "Drawing No"), ("revision", "Rev"),
                          ("date", "Date"), ("scale", "Scale"), ("project_name", "Project")]:
        if data.get(fname):
            info_parts.append(f"{label}: {data[fname]}")
    if data.get("grid_lines"):
        info_parts.append(f"Grid axes: {', '.join(data['grid_lines'])}")
    if data.get("levels"):
        lvls = [l.get("label", "") for l in data["levels"] if l.get("label")]
        if lvls:
            info_parts.append(f"Levels: {', '.join(lvls[:5])}")
    if data.get("materials"):
        m = data["materials"]
        m_parts = [f"{k}:{v}" for k, v in m.items() if v]
        if m_parts:
            info_parts.append(f"Materials: {', '.join(m_parts)}")
    pk = data.get("parking", {}) or {}
    if any(pk.values()):
        p_parts = []
        if pk.get("car_count"):
            p_parts.append(f"{pk['car_count']} car stalls")
        for k in ("bicycle", "van", "motorcycle", "loading"):
            if pk.get(k):
                p_parts.append(k)
        if p_parts:
            info_parts.append(f"Parking: {', '.join(p_parts)}")
    for label, key in (("Lifts", "lifts"), ("Stairs", "stairs"), ("Fire exits", "fire_exits")):
        items = data.get(key) or []
        if items:
            ids = ", ".join(str(i.get("id") or i.get("label") or "") for i in items
                           if i.get("id") or i.get("label"))
            info_parts.append(f"{label}: {len(items)}" + (f" ({ids})" if ids else ""))
    if info_parts:
        lines.append(f"\n**Key Information**: {'; '.join(info_parts)}")

    # ── Room Labels ────────────────────────────────────────────────────────────
    # parseRoomItems() in ReviewPipelinePanel expects "Name: detail" or "Name (detail)"
    if data.get("spaces"):
        lines.append("\n**Room Labels:**")
        for s in data["spaces"]:
            name = s.get("name", "?")
            area = s.get("area", "")
            cnt = s.get("count", 1)
            detail = area if area else ""
            if cnt and int(cnt) > 1:
                detail = (detail + f" ×{cnt}").strip()
            if detail:
                lines.append(f"  - {name}: {detail}")
            else:
                lines.append(f"  - {name}")

    # ── Equipment / Systems ────────────────────────────────────────────────────
    # Includes structural elements (beams, columns, slabs) and MEP equipment
    equip_lines: list[str] = []
    for b in (data.get("beams") or []):
        parts = [b.get("id", "?"), b.get("size", "")]
        if b.get("top_bars"):    parts.append(f"Top:{b['top_bars']}")
        if b.get("bottom_bars"): parts.append(f"Bot:{b['bottom_bars']}")
        if b.get("stirrups"):    parts.append(f"Links:{b['stirrups']}")
        if b.get("span"):        parts.append(f"Span:{b['span']}")
        if b.get("notes"):       parts.append(f"({b['notes']})")
        equip_lines.append("Beam " + " | ".join(p for p in parts if p))
    for c in (data.get("columns") or []):
        parts = [c.get("id", "?"), c.get("size", "")]
        if c.get("bars"):  parts.append(f"Bars:{c['bars']}")
        if c.get("links"): parts.append(f"Links:{c['links']}")
        equip_lines.append("Column " + " | ".join(p for p in parts if p))
    for s in (data.get("slabs") or []):
        parts = [s.get("id", "?"), f"thk:{s['thickness']}mm" if s.get("thickness") else ""]
        if s.get("top_mesh"):    parts.append(f"Top:{s['top_mesh']}")
        if s.get("bottom_mesh"): parts.append(f"Bot:{s['bottom_mesh']}")
        equip_lines.append("Slab " + " | ".join(p for p in parts if p))
    for w in (data.get("walls") or []):
        parts = [w.get("id", "?"), f"thk:{w['thickness']}mm" if w.get("thickness") else "",
                 w.get("type", "")]
        equip_lines.append("Wall " + " | ".join(p for p in parts if p))
    for e in (data.get("equipment") or []):
        eq = e.get("label", "?")
        if e.get("location"): eq += f": {e['location']}"
        if e.get("size"):     eq += f" ({e['size']})"
        equip_lines.append(eq)
    if equip_lines:
        lines.append("\n**Equipment / Systems:**")
        for el in equip_lines:
            lines.append(f"  - {el}")

    # ── Doors / Openings ───────────────────────────────────────────────────────
    if data.get("door_types"):
        lines.append("\n**Doors / Openings:**")
        for d in data["door_types"]:
            cnt = f" ×{d['count']}" if d.get("count") else ""
            typ = f" ({d['type']})" if d.get("type") else ""
            lines.append(f"  - {d.get('id','?')}: {d.get('size','?')}{typ}{cnt}")

    # ── Dimensions ─────────────────────────────────────────────────────────────
    if data.get("key_dimensions"):
        lines.append("\n**Dimensions:**")
        lines.append("  " + ", ".join(str(d) for d in data["key_dimensions"][:20]))

    # ── Standards Referenced ───────────────────────────────────────────────────
    if data.get("standards"):
        lines.append("\n**Standards Referenced:**")
        for s in data["standards"]:
            lines.append(f"  - {s}")

    # ── Annotations / Notes ────────────────────────────────────────────────────
    if data.get("general_notes"):
        lines.append("\n**Annotations / Notes:**")
        for n in data["general_notes"][:8]:
            lines.append(f"  - {n}")

    # ── Issues / Observations ──────────────────────────────────────────────────
    if data.get("issues"):
        lines.append("\n**Issues / Observations:**")
        for i in data["issues"]:
            lines.append(f"  - {i}")

    return "\n".join(lines) if lines else _json.dumps(data, indent=2)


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
        max_vision_pages = min(page_count, 20)
        logger.info("Converting first %d pages to images (dpi=%d)", max_vision_pages, settings.vision_dpi)
        image_paths = pdf_pages_to_images(file_path, upload_dir, dpi=settings.vision_dpi, max_pages=max_vision_pages)
        logger.info("Generated %d page images", len(image_paths))

        # 4. Run vision analysis
        vision_analyses = []
        if image_paths:
            logger.info("Running Gemini vision analysis on %d pages at %d DPI", max_vision_pages, settings.vision_dpi)
            for i in range(max_vision_pages):
                logger.info("Analyzing page %d/%d with Gemini Vision", i + 1, max_vision_pages)
                analysis = analyze_page_with_vision(image_paths[i], None, i + 1)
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
        parts.append("\n## Vision Analysis (Gemini 2.5 Flash)")
        for va in result["vision_analyses"]:
            parts.append(f"\n### Page {va['page']} Analysis")
            parts.append(va.get("analysis", "No analysis available"))

    return "\n".join(parts)
