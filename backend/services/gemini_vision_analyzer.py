"""Analyze submittal PDF drawings using Google Gemini Vision.

Pipeline:
  1. fetch_ai_review_docs() → submittal attachment URL
  2. download_document() → save PDF to temp dir
  3. pdf_pages_to_images() → PNG images per page
  4. fitz (PyMuPDF) → extract text blocks + page dimensions per page
  5. Gemini Vision(image + block list) → anchor JSON per page (NO coordinates)
  6. anchor_resolver → convert anchors to exact bboxes from text layer
  7. Return list of annotation dicts ready for the Syncfusion viewer
"""
from __future__ import annotations

import json
import logging
import re
import tempfile
import uuid
from pathlib import Path

import fitz  # PyMuPDF
from google import genai
from google.genai import types as genai_types

from backend.config import get_settings
from backend.services.anchor_resolver import resolve as resolve_anchor
from backend.services.document_downloader import (
    collect_document_urls,
    download_document,
    fetch_ai_review_docs,
)
from backend.services.drawing_processor import (
    build_regions,
    detect_parking_stall_zones,
    extract_page_blocks,
    pdf_pages_to_images,
)

logger = logging.getLogger(__name__)

# ── Gemini prompt ─────────────────────────────────────────────────────────────

_GEMINI_PROMPT = """You are a professional construction document reviewer specializing in engineering drawings and submittals.

Analyze this drawing/submittal page and identify ALL issues AND zones of interest, including:
- Missing or illegible labels, tags, dimensions, or callouts
- Code compliance concerns or standard violations
- Incomplete specifications or details
- Discrepancies or inconsistencies
- Missing revision marks or title block information
- Any other concerns a project engineer should review

ALSO annotate the following zones as severity "Information" (these are not errors — just region markers).
These zone markers are MANDATORY — emit them EVEN IF you have already reached the 25-finding limit above:
- Car parking zones (numbered stalls like 01–22): label "Car Parking Zone"
  • anchor_text MUST include the FIRST visible stall number AND the LAST visible stall number (e.g. ["01", "22"]).
    The resolver unions both positions to draw a box spanning the whole zone.
  • Also include any nearby zone label ("BICYCLE PARKING STAND", "CAR PARKING", "VISITORS PARKING") if present.
  • If stalls are split into two groups (e.g. 01–22 on right, 23–37 on left), emit TWO separate annotations.
- Bicycle parking areas: label "Bicycle Parking", anchor_text: ["BICYCLE PARKING STAND"] or similar exact text
- Motorcycle parking: label "Motorcycle Parking", anchor to label text
- Loading / unloading areas: label "Loading Area", anchor to the exact text label on the drawing
- POD parking / visitor parking: label "POD Parking Zone", anchor to label text

DO NOT flag the following — they are pre-existing review annotations, not findings:
- RFI callout notes already written on the drawing (e.g. "REFER RFI #...", "RFI RESPONSE", "PER RFI")
- Red markup text or handwritten consultant comments stamped on the sheet
- Revision clouds or markup overlays added by a reviewer
- Notes saying "IT SHOULD BE OPEN", "REVISE SECTION", "AS PER RFI" — these are existing markup, not new findings

You do NOT produce coordinates. You produce anchors. A downstream resolver converts anchors into exact geometry using the text layer. Any region you emit without a resolvable anchor will be discarded.

Return ONLY a valid JSON array — no markdown, no explanation, no extra text.
Each item must follow this exact schema:
[
  {
    "severity": "Error",
    "label": "Brief 2-5 word name",
    "summary": "Clear description of the issue in one or two sentences",
    "region_kind": "finding",
    "anchor_object_ids": ["pg1_blk5"],
    "anchor_text": ["exact verbatim string as it appears on sheet"],
    "anchor_tag": "SL10",
    "anchor_view": "GF SECTION",
    "subject_vs_label": "subject",
    "subject_description": null,
    "confidence": 0.85,
    "not_covered": null
  }
]

Field rules:
- severity: "Error" (critical/missing/non-compliant), "Warning" (clarification needed), or "Information" (observation/recommendation)
- label: 2-5 words identifying the element (e.g. "Beam Tag Mismatch", "Blank Sub-Contractor Field")
- summary: 1-2 sentence description with counts and dimensions where known
- anchor_object_ids: IDs from the block list below (e.g. "pg2_blk15"). Preferred when available.
- anchor_text: exact character-for-character string as it appears on the sheet. Copy verbatim — same case, same spacing, same punctuation, same abbreviations. If you are not certain of the exact spelling, use anchor_tag instead. Do NOT paraphrase, summarize or rephrase. Wrong: "RFI Response Note". Right: "REFER RFI #P169-NCC-TS-RFI-AR-00008 RESPONSE". Wrong: "Open Section Note". Right: "IT SHOULD BE OPEN REVISE SECTION". If several strings identify it, list all.
- anchor_tag: the mark or tag if one exists (D19, C1, GL54, SL10, S03)
- anchor_view: the view label the subject sits in (e.g. "GF SECTION", "SL10 SECTION LOUVERS")
- subject_vs_label:
  • "subject"    — the anchor IS the thing with the problem (wrong dimension, incorrect hatch, present-but-wrong content)
  • "label_only" — the anchor is a text note that REFERS to the actual subject you cannot locate (e.g. "SLOPE: 5%" refers to the ramp; "12% SLOPE" refers to the ramp surface)
- subject_description: when subject_vs_label is "label_only", describe in plain words what should actually be boxed (e.g. "the vehicle ramp that this slope note labels")
- confidence: 0.0 to 1.0 — your self-assessed certainty that this is a genuine issue
- not_covered: null, or a short phrase stating what the resolved box will NOT include

HARD RULES:
1. NEVER output x_pct, y_pct, w_pct, h_pct, bounds, bbox, x, y, width, height, or any numeric position. If you are tempted to, emit the anchor instead.
2. If you cannot supply at least one of anchor_object_ids, anchor_text, or anchor_tag — DO NOT emit the region. A missing region is correct; a guessed one is a defect.
3. Never anchor to a string that appears more than once on the sheet unless you also give anchor_view and a second nearby string in anchor_text to disambiguate.
4. One region per finding. Do not emit several regions for one issue.
5. Maximum 40 findings per page (Errors + Warnings + Information zone markers combined). Always include ALL detected parking/bicycle/loading zones even if near the limit.
6. Return [] if no issues found."""


# ── JSON parsing ──────────────────────────────────────────────────────────────

def _parse_gemini_json(text: str) -> list[dict]:
    """Extract a JSON array from Gemini's response text (strips markdown fences)."""
    text = text.strip()
    text = re.sub(r'^```(?:json)?\s*', '', text, flags=re.MULTILINE)
    text = re.sub(r'```\s*$', '', text, flags=re.MULTILINE)
    match = re.search(r'\[.*\]', text, re.DOTALL)
    if not match:
        return []
    try:
        return json.loads(match.group())
    except json.JSONDecodeError as e:
        logger.warning("[GEMINI-ANALYZER] JSON decode error: %s", e)
        return []


# ── OCR fallback for scanned pages ───────────────────────────────────────────

async def _ocr_blocks_with_vision(
    img_path: str, page_num: int, page_w: float, page_h: float
) -> list[dict]:
    """Run GPT-4o vision on a scanned page to extract text with approximate bboxes.

    Same OCR pattern as rfi_review/graph.py._ocr_with_vision().
    Returns blocks compatible with extract_page_blocks() output.
    """
    import base64
    from langchain_openai import ChatOpenAI
    from langchain_core.messages import HumanMessage

    settings = get_settings()
    with open(img_path, "rb") as f:
        img_b64 = base64.b64encode(f.read()).decode()

    llm = ChatOpenAI(model="gpt-4o", max_tokens=3000, api_key=settings.openai_api_key)
    msg = HumanMessage(content=[
        {"type": "text", "text": (
            "Extract ALL visible text from this drawing page. "
            "Return ONLY a JSON array, each item: "
            "{\"text\": \"...\", \"x_pct\": 0.0, \"y_pct\": 0.0, \"w_pct\": 0.1, \"h_pct\": 0.05} "
            "Coordinates are fractions 0.0-1.0 of image dimensions. No commentary."
        )},
        {"type": "image_url", "image_url": {
            "url": f"data:image/png;base64,{img_b64}", "detail": "high"
        }},
    ])
    try:
        resp = await llm.ainvoke([msg])
        raw = re.search(r'\[.*\]', resp.content or "", re.DOTALL)
        if not raw:
            return []
        items = json.loads(raw.group())
        blocks = []
        for i, item in enumerate(items):
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            x0 = float(item.get("x_pct", 0)) * page_w
            y0 = float(item.get("y_pct", 0)) * page_h
            x1 = (float(item.get("x_pct", 0)) + float(item.get("w_pct", 0.1))) * page_w
            y1 = (float(item.get("y_pct", 0)) + float(item.get("h_pct", 0.05))) * page_h
            blocks.append({
                "id": f"pg{page_num}_ocr{i}",
                "page": page_num,
                "text": text,
                "bbox_pt": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)],
                "bbox_norm": [
                    round(x0 / page_w, 4), round(y0 / page_h, 4),
                    round(x1 / page_w, 4), round(y1 / page_h, 4),
                ],
                "font_size": 10.0,
            })
        return blocks
    except Exception as e:
        logger.warning("[GEMINI-ANALYZER] OCR fallback failed for page %d: %s", page_num, e)
        return []


# ── Parking zone visual detector ─────────────────────────────────────────────

async def _detect_parking_zones_with_vision(
    img_path: str,
    page_num: int,
    page_w: float,
    page_h: float,
    user_prompt: str = "",
) -> list[dict]:
    """Dedicated Gemini Vision call to locate zones using visual coordinates.

    Unlike the main review pass (which uses anchor text), this call asks Gemini
    to return approximate bounding boxes as fractions of the image size.
    This works even when elements are embedded in vector graphics (not text-extractable).
    """
    settings = get_settings()
    client = genai.Client(api_key=settings.gemini_api_key)

    if user_prompt.strip():
        prompt = f"""The user has requested: "{user_prompt}"

This is a construction floor plan drawing. Scan the ENTIRE drawing carefully and find ALL instances of what the user asked for — do not stop at the first one.
Return ONLY what the user asked for — nothing else.

COMPLETENESS IS CRITICAL: If there are 2 fire exits, return 2 objects. If there are 5 staircases, return 5 objects. Never merge multiple instances into one.

For EACH individual instance you find, return one JSON object:
{{
  "label": "<short label matching what user asked for>",
  "description": "<brief location description, e.g. 'north-east corner near staircase'>",
  "x_pct": 0.65,
  "y_pct": 0.20,
  "w_pct": 0.10,
  "h_pct": 0.15
}}

Coordinate rules (IMPORTANT — be accurate):
- x_pct: left edge as fraction of total image WIDTH (0.0 = far left, 1.0 = far right)
- y_pct: top edge as fraction of total image HEIGHT (0.0 = very top, 1.0 = very bottom)
- w_pct: width of box as fraction of image WIDTH
- h_pct: height of box as fraction of image HEIGHT
- Box must tightly wrap the element — not too small, not the whole page

Visual hints for common architectural elements:
- Fire exits / Emergency exits: look for ANY of these — door swing arcs with "EXIT", "FIRE EXIT", "EMERGENCY EXIT", "EX", "FE", "FD" (fire door) labels; green arrows; doors on the building perimeter with outward swing; staircase enclosures with exit doors; hatched or shaded door openings marked as exits
- Staircases: step-like hatching inside a rectangular enclosure, "STAIR", "ST", "SC" labels
- Lifts / Elevators: square/rectangular cores with "X", "EV", "LIFT", or "L" label
- Parking stalls: numbered rectangular bays, car silhouettes, "P" / "PARKING" labels
- Toilets / WC: fixtures like WC pan, urinal, sink symbols inside a room
- Columns: filled solid squares/circles on a grid
- Doors: arc sweep symbols at wall openings

IMPORTANT: Annotate the GRAPHICAL element in the main drawing area — NOT text in schedule tables or legends at the bottom/sides of the sheet. Those are data tables, not the element itself.

Return ONLY a valid JSON array. No markdown, no explanation.
Return [] ONLY if the requested element is genuinely not present anywhere on this page."""
    else:
        prompt = """Look at this construction floor plan drawing carefully.

Find these standard zones:
1. Car parking stall areas (numbered stalls with car graphics)
2. Bicycle parking stands
3. Motorcycle parking areas
4. Loading / unloading areas
5. Staircases (stair symbols, stair cores, stairwells)
6. Lifts / elevators (lift shafts, elevator cores — usually square/rectangular cores with an "X" or "EV" label)

For EACH zone you find, return one JSON object:
{
  "label": "Car Parking Zone",
  "description": "e.g. stalls 01-22, right side of drawing",
  "x_pct": 0.65,
  "y_pct": 0.20,
  "w_pct": 0.25,
  "h_pct": 0.55
}

Coordinate rules:
- x_pct: left edge as fraction of total image WIDTH
- y_pct: top edge as fraction of total image HEIGHT
- w_pct: width of box as fraction of image WIDTH
- h_pct: height of box as fraction of image HEIGHT
- Box must cover the FULL zone including all graphics

Return ONLY a valid JSON array. No markdown, no explanation.
Return [] if none of these zones are visible on this page."""

    try:
        with open(img_path, "rb") as f:
            img_bytes = f.read()

        response = client.models.generate_content(
            model=settings.gemini_vision_model,
            contents=[
                prompt,
                genai_types.Part.from_bytes(data=img_bytes, mime_type="image/png"),
            ],
        )
        raw = response.text if hasattr(response, "text") else ""
        items = _parse_gemini_json(raw)
        logger.info("[PARKING-DETECT] Page %d: Gemini returned %d parking zones", page_num, len(items))

        zones = []
        for item in items:
            try:
                xp = float(item.get("x_pct", 0))
                yp = float(item.get("y_pct", 0))
                wp = float(item.get("w_pct", 0.1))
                hp = float(item.get("h_pct", 0.1))
            except (TypeError, ValueError):
                continue
            # Clamp to valid range
            xp = max(0.0, min(1.0, xp))
            yp = max(0.0, min(1.0, yp))
            wp = max(0.01, min(1.0 - xp, wp))
            hp = max(0.01, min(1.0 - yp, hp))

            x0 = round(xp * page_w, 2)
            y0 = round(yp * page_h, 2)
            x1 = round((xp + wp) * page_w, 2)
            y1 = round((yp + hp) * page_h, 2)
            label = str(item.get("label", "Parking Zone")).strip()
            desc = str(item.get("description", "")).strip()

            zones.append({
                "id": str(uuid.uuid4()),
                "page": page_num,
                "type": "Rectangle",
                "bounds": {"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0},
                "severity": "Information",
                "label": label,
                "element": label,
                "summary": desc,
                "comment": desc,
                "status": "pending",
                "region_kind": "extraction",
                "anchor_type": "direct",
                "confidence": 0.80,
                "not_covered": None,
                "bbox_pt": [x0, y0, x1, y1],
                "bbox_norm": [
                    round(x0 / page_w, 4), round(y0 / page_h, 4),
                    round(x1 / page_w, 4), round(y1 / page_h, 4),
                ],
                "page_width_pt": round(page_w, 2),
                "page_height_pt": round(page_h, 2),
                "page_rotation_deg": 0,
                "coords_are_post_rotation": True,
            })
        return zones

    except Exception as e:
        logger.warning("[PARKING-DETECT] Parking vision detection failed page %d: %s", page_num, e)
        return []


# ── Main analyzer ─────────────────────────────────────────────────────────────

async def analyze_submittal_with_gemini(
    submittal_item_id: int,
    token: str,
    user_id: str,
    base_url: str,
    cdn_url: str,
    project_id: str,
) -> list[dict]:
    """Download a submittal PDF, analyze each page with Gemini Vision, and return annotations.

    Returns a list of annotation dicts compatible with the Syncfusion PDF viewer:
      [{id, page, type, bounds: {x, y, width, height}, severity, label, summary, status, ...}]
    """
    settings = get_settings()

    if not settings.gemini_api_key:
        raise ValueError(
            "GEMINI_API_KEY is not set in .env — "
            "add it to /var/www/html/Document_AI/.env and restart the server."
        )

    client = genai.Client(api_key=settings.gemini_api_key)

    # 1. Fetch submittal document URLs via PHP API
    logger.info("[GEMINI-ANALYZER] Fetching review docs for submittal %d", submittal_item_id)
    review_docs = fetch_ai_review_docs(token, user_id, submittal_item_id, base_url)
    doc_urls = collect_document_urls(
        review_docs,
        base_url,
        cdn_url=cdn_url,
        submittal_project_id=int(project_id) if project_id and project_id.isdigit() else None,
    )

    submittal_docs = [d for d in doc_urls if d["type"] == "submittal"]
    if not submittal_docs:
        raise ValueError(
            f"No submittal PDF attachment found for submittal_item_id={submittal_item_id}"
        )

    pdf_url = submittal_docs[0]["url"]
    logger.info("[GEMINI-ANALYZER] PDF URL: %s", pdf_url[:120])

    all_annotations: list[dict] = []

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        pdf_path = tmp_path / "submittal.pdf"

        # 2. Download the PDF
        if not download_document(pdf_url, pdf_path):
            raise RuntimeError(f"Failed to download submittal PDF from: {pdf_url[:120]}")

        # 3. Open fitz doc once — extract page dimensions AND text blocks for all pages.
        #    Keep doc open: the page object is passed to the resolver for ink-density checks.
        doc = fitz.open(str(pdf_path))
        page_info: list[tuple[float, float, int]] = []
        pg_blocks_per_page: list[list[dict]] = []
        for page in doc:
            bounds = page.bound()  # post-rotation displayed bounds
            page_info.append((bounds.width, bounds.height, page.rotation))
            blocks, _, _, _ = extract_page_blocks(page)
            pg_blocks_per_page.append(blocks)
        # Do NOT close here — page objects needed for ink-density during resolution below
        logger.info("[GEMINI-ANALYZER] PDF has %d pages", len(page_info))

        # 4. Convert pages to images (limited to gemini_max_pages)
        max_pages = min(len(page_info), settings.gemini_max_pages)
        image_paths = pdf_pages_to_images(
            pdf_path, tmp_path,
            dpi=settings.vision_dpi,
            max_pages=max_pages,
        )
        logger.info("[GEMINI-ANALYZER] Converted %d pages to images at %d DPI",
                    len(image_paths), settings.vision_dpi)

        # 5. Analyze each page with Gemini Vision
        for page_idx, img_path in enumerate(image_paths):
            page_num = page_idx + 1
            page_w_pt, page_h_pt, page_rot = page_info[page_idx]
            pg_blocks = pg_blocks_per_page[page_idx]

            # If scanned page (no/sparse text layer), run GPT-4o OCR fallback
            if len(pg_blocks) < 5:
                logger.info("[GEMINI-ANALYZER] Page %d: sparse text (%d blocks) — running OCR fallback",
                            page_num, len(pg_blocks))
                pg_blocks = await _ocr_blocks_with_vision(img_path, page_num, page_w_pt, page_h_pt)
                logger.info("[GEMINI-ANALYZER] Page %d: OCR extracted %d blocks", page_num, len(pg_blocks))

            logger.info("[GEMINI-ANALYZER] Analyzing page %d/%d (%.0fx%.0f pt, rot=%d°, %d blocks)",
                        page_num, len(image_paths), page_w_pt, page_h_pt, page_rot, len(pg_blocks))

            # Build block context list for prompt (cap at 150 blocks to limit tokens)
            block_context = "\n".join(
                f'[{b["id"]}] "{b["text"]}"'
                for b in pg_blocks[:150]
            )
            full_prompt = (
                _GEMINI_PROMPT
                + f"\n\nText blocks extracted from this page (use these IDs in anchor_object_ids):\n"
                + block_context
            )

            try:
                with open(img_path, "rb") as f:
                    img_bytes = f.read()

                response = client.models.generate_content(
                    model=settings.gemini_vision_model,
                    contents=[
                        full_prompt,
                        genai_types.Part.from_bytes(data=img_bytes, mime_type="image/png"),
                    ],
                )

                raw_text = response.text if hasattr(response, "text") else ""
                logger.debug("[GEMINI-ANALYZER] Page %d raw response: %s", page_num, raw_text[:400])

                logger.info("[GEMINI-ANALYZER] Page %d: main review skipped — zone-detection mode only",
                            page_num)

                # Zone detection via Gemini Vision (parking, staircase, lift — visual coordinates)
                parking_vision_zones = await _detect_parking_zones_with_vision(
                    img_path, page_num, page_w_pt, page_h_pt
                )
                all_annotations.extend(parking_vision_zones)
                if parking_vision_zones:
                    logger.info("[GEMINI-ANALYZER] Page %d: %d parking zones from vision detector",
                                page_num, len(parking_vision_zones))


            except Exception as e:
                logger.error("[GEMINI-ANALYZER] Error on page %d: %s", page_num, e)
                continue

        doc.close()  # close after all pages processed (kept open for ink-density checks)

    logger.info("[GEMINI-ANALYZER] Total annotations for submittal %d: %d",
                submittal_item_id, len(all_annotations))
    return all_annotations


# ── Prompt-to-region keyword filter ──────────────────────────────────────────

def _region_matches_prompt(region: dict, user_prompt: str) -> bool:
    """Return True if a text-layer region is relevant to the user's annotation request.

    Compares region label/summary against keyword groups derived from user_prompt.
    Used to filter build_regions() and detect_parking_stall_zones() results so only
    the zones the user asked for are returned.
    """
    p = user_prompt.lower()
    label = region.get("label", "").lower()
    summary = region.get("summary", "").lower()
    combined = label + " " + summary

    # If no user prompt, include everything
    if not p.strip():
        return True

    parking_words = {"parking", "bicycle", "bike", "car", "vehicle", "van", "motorcycle",
                     "loading", "stall", "bay", "pod"}
    fire_words = {"fire", "exit", "emergency", "escape", "fhc", "hose", "sprinkler",
                  "smoke", "shaft", "pressur"}
    level_words = {"level", "ffl", "datum", "elevation", "floor level", "sfl", "ssl"}

    if any(w in p for w in parking_words) and any(w in combined for w in {"parking", "stall", "bay", "loading"}):
        return True
    if any(w in p for w in fire_words) and any(w in combined for w in {"fire", "exit", "safety"}):
        return True
    if any(w in p for w in level_words) and "level" in combined:
        return True
    return False


def _prompt_keywords(user_prompt: str) -> set[str]:
    """Return lowercase keywords extracted from user_prompt for block-level text filtering.

    Maps prompt intent to actual text strings expected inside PDF text blocks.
    """
    p = user_prompt.lower()
    kws: set[str] = set()
    if any(w in p for w in {"bicycle", "bike"}):
        kws.update({"bicycle", "bike"})
    if any(w in p for w in {"parking", "park"}):
        kws.update({"parking", "park"})
    if any(w in p for w in {"fire", "exit", "emergency", "escape", "fhc"}):
        kws.update({"fire", "exit", "emergency", "escape", "fhc", "hose"})
    if any(w in p for w in {"stair", "staircase"}):
        kws.update({"stair"})
    if any(w in p for w in {"lift", "elevator"}):
        kws.update({"lift", "elevator"})
    if any(w in p for w in {"level", "ffl", "datum"}):
        kws.update({"level", "ffl", "datum"})
    if any(w in p for w in {"loading", "bay"}):
        kws.update({"loading", "bay"})
    # Generic fallback: use all words ≥ 4 chars from the prompt
    if not kws:
        kws = {w for w in p.split() if len(w) >= 4}
    return kws


# Action verbs and stop-words that should never count as content keywords
_PROMPT_STOPWORDS = frozenset({
    "annotate", "highlight", "mark", "label", "show", "find", "locate",
    "detect", "identify", "point", "where", "look", "map", "outline",
    "circle", "box", "the", "and", "for", "that", "this", "with",
    "all", "any", "each", "every", "on", "in", "at", "of", "to",
    "a", "an", "me", "my", "us", "our", "out",
})


def _content_keywords(user_prompt: str) -> list[str]:
    """Return ordered content words from user_prompt (action verbs and stopwords removed).

    Used for phrase-level block matching so 'annotate chilled water pump room'
    extracts ['chilled', 'water', 'pump', 'room'] and matches ONLY blocks
    containing all four words — not every block with just 'room'.
    """
    return [
        w for w in user_prompt.lower().split()
        if w not in _PROMPT_STOPWORDS and len(w) >= 3
    ]


def _region_to_annotation(region: dict) -> dict:
    """Convert a build_regions() / detect_parking_stall_zones() dict to annotation format."""
    bbox = region.get("bbox_pt", [0, 0, 10, 10])
    x0, y0, x1, y1 = bbox
    pw = region.get("page_width_pt", 1)
    ph = region.get("page_height_pt", 1)
    return {
        "id": str(uuid.uuid4()),
        "page": region.get("page", 1),
        "type": "Rectangle",
        "bounds": {"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0},
        "severity": "Information",
        "label": region.get("label", "Detected Zone"),
        "element": region.get("label", ""),
        "summary": region.get("summary", ""),
        "comment": region.get("summary", ""),
        "status": "pending",
        "region_kind": region.get("region_kind", "extraction"),
        "anchor_type": "direct",
        "confidence": region.get("confidence", 0.75),
        "not_covered": None,
        "bbox_pt": [x0, y0, x1, y1],
        "bbox_norm": region.get("bbox_norm", [
            round(x0 / pw, 4), round(y0 / ph, 4),
            round(x1 / pw, 4), round(y1 / ph, 4),
        ]),
        "page_width_pt": round(pw, 2),
        "page_height_pt": round(ph, 2),
        "page_rotation_deg": region.get("page_rotation_deg", 0),
        "coords_are_post_rotation": True,
    }


# ── Focused prompt builder ────────────────────────────────────────────────────

def _build_focused_prompt(user_prompt: str) -> str:
    """Wrap the base Gemini prompt with the user's natural language instruction."""
    return (
        f'The user has requested: "{user_prompt}"\n'
        f"Focus ONLY on detecting and annotating what the user asked for.\n"
        f"Ignore unrelated issues unless they are critical errors (severity=Error).\n\n"
        + _GEMINI_PROMPT
    )


# ── Upload-based annotator ────────────────────────────────────────────────────

async def analyze_upload_with_prompt(
    upload_id: str,
    user_prompt: str,
) -> list[dict]:
    """Annotate an already-uploaded PDF using a natural language prompt.

    Loads the PDF from the local upload cache (uploads/drawings/{upload_id}/),
    runs Gemini Vision with a prompt focused on the user's request, and returns
    annotation dicts compatible with the Syncfusion PDF viewer.
    """
    from backend.services.drawing_processor import get_upload_dir

    settings = get_settings()

    if not settings.gemini_api_key:
        raise ValueError(
            "GEMINI_API_KEY is not set in .env — "
            "add it to /var/www/html/Document_AI/.env and restart the server."
        )

    upload_dir = get_upload_dir(upload_id)
    pdf_candidates = list(upload_dir.glob("*.pdf"))
    if not pdf_candidates:
        raise FileNotFoundError(f"No PDF found for upload_id={upload_id} in {upload_dir}")

    pdf_path = pdf_candidates[0]
    logger.info("[GEMINI-UPLOAD] Annotating upload %s (%s) with prompt: %s",
                upload_id, pdf_path.name, user_prompt[:80])

    client = genai.Client(api_key=settings.gemini_api_key)
    focused_prompt = _build_focused_prompt(user_prompt)
    all_annotations: list[dict] = []

    doc = fitz.open(str(pdf_path))
    page_info: list[tuple[float, float, int]] = []
    pg_blocks_per_page: list[list[dict]] = []
    for page in doc:
        bounds = page.bound()
        page_info.append((bounds.width, bounds.height, page.rotation))
        blocks, _, _, _ = extract_page_blocks(page)
        pg_blocks_per_page.append(blocks)

    max_pages = min(len(page_info), settings.gemini_max_pages)
    with tempfile.TemporaryDirectory() as tmp_dir:
        image_paths = pdf_pages_to_images(
            pdf_path, Path(tmp_dir),
            dpi=settings.vision_dpi,
            max_pages=max_pages,
        )

        for page_idx, img_path in enumerate(image_paths):
            page_num = page_idx + 1
            page_w_pt, page_h_pt, _ = page_info[page_idx]
            pg_blocks = pg_blocks_per_page[page_idx]

            if len(pg_blocks) < 5:
                pg_blocks = await _ocr_blocks_with_vision(img_path, page_num, page_w_pt, page_h_pt)

            block_context = "\n".join(
                f'[{b["id"]}] "{b["text"]}"'
                for b in pg_blocks[:150]
            )
            full_prompt = (
                focused_prompt
                + "\n\nText blocks extracted from this page (use these IDs in anchor_object_ids):\n"
                + block_context
            )

            try:
                page_rot = page_info[page_idx][2]

                # ── STEP 1: Text-layer detections (exact PDF coordinates, always accurate) ──
                # build_regions() finds labeled zones ("BICYCLE PARKING STAND", fire exits,
                # etc.) directly from the PDF text layer — pixel-perfect positioning.
                text_regions = build_regions(pg_blocks, page_w_pt, page_h_pt, page_num, page_rot)
                text_layer_hit = False
                kws = _prompt_keywords(user_prompt)
                for region in text_regions:
                    if not _region_matches_prompt(region, user_prompt):
                        continue
                    # Annotate each individual matching text block (tight bbox),
                    # rather than the union bbox of the whole region group which can
                    # span unrelated schedule tables adjacent to the target element.
                    block_hits = 0
                    for block_id in region.get("member_ids", []):
                        blk = next((b for b in pg_blocks if b["id"] == block_id), None)
                        if not blk:
                            continue
                        if kws and not any(kw in blk["text"].lower() for kw in kws):
                            continue
                        bpt = blk.get("bbox_pt")
                        if not bpt or len(bpt) < 4:
                            continue
                        bx0, by0, bx1, by1 = bpt
                        if bx1 <= bx0 or by1 <= by0:
                            continue
                        pw_blk = region.get("page_width_pt", page_w_pt)
                        ph_blk = region.get("page_height_pt", page_h_pt)
                        # Skip schedule/legend table entries:
                        # A table row label is typically < 25pt tall AND sits in the
                        # bottom 30% of the sheet (schedule band). These are legend text
                        # entries, not drawing-area annotations — let visual fallback
                        # find the actual graphical element instead.
                        blk_h_pt = by1 - by0
                        y_center_norm = ((by0 + by1) / 2) / ph_blk if ph_blk else 0
                        if blk_h_pt < 25 and y_center_norm > 0.70:
                            logger.debug(
                                "[GEMINI-UPLOAD] Skip schedule label '%s' (h=%.1fpt, y_ctr=%.0f%%)",
                                blk["text"], blk_h_pt, y_center_norm * 100,
                            )
                            continue
                        bnorm = blk.get("bbox_norm", [
                            round(bx0 / pw_blk, 4), round(by0 / ph_blk, 4),
                            round(bx1 / pw_blk, 4), round(by1 / ph_blk, 4),
                        ])
                        all_annotations.append({
                            "id": str(uuid.uuid4()),
                            "page": page_num,
                            "type": "Rectangle",
                            "bounds": {"x": bx0, "y": by0, "width": bx1 - bx0, "height": by1 - by0},
                            "severity": "Information",
                            "label": region.get("label"),
                            "element": region.get("label", ""),
                            "summary": blk["text"],
                            "comment": blk["text"],
                            "status": "pending",
                            "region_kind": "extraction",
                            "anchor_type": "direct",
                            "confidence": 0.90,
                            "not_covered": None,
                            "bbox_pt": [bx0, by0, bx1, by1],
                            "bbox_norm": bnorm,
                            "page_width_pt": round(pw_blk, 2),
                            "page_height_pt": round(ph_blk, 2),
                            "page_rotation_deg": page_rot,
                            "coords_are_post_rotation": True,
                        })
                        block_hits += 1
                    if block_hits > 0:
                        text_layer_hit = True
                        logger.info("[GEMINI-UPLOAD] Text-layer match: %s on page %d (%d blocks)",
                                    region.get("label"), page_num, block_hits)
                    else:
                        # All matching blocks were schedule/legend entries (tiny height,
                        # bottom of sheet). Don't count as a drawing-area match so the
                        # visual fallback can locate the actual graphical element.
                        logger.info("[GEMINI-UPLOAD] Skipped schedule-only match for '%s' — visual fallback will run",
                                    region.get("label"))

                # detect_parking_stall_zones() clusters CAR stall numbers (07, 08 … 14).
                # Only run for explicit car/vehicle requests — not bicycle/fire/stair.
                # Also filter out oversized zones (> 15% page area) which happen when
                # all stalls merge into one giant bbox that covers half the drawing.
                car_words = {"car", "vehicle", "stall", "bay", "pod", "automobile"}
                if not user_prompt.strip() or any(w in user_prompt.lower() for w in car_words):
                    stall_zones = detect_parking_stall_zones(
                        pg_blocks, page_w_pt, page_h_pt, page_num, page_rot
                    )
                    page_area = page_w_pt * page_h_pt
                    for zone in stall_zones:
                        bn = zone.get("bbox_norm", [0, 0, 1, 1])
                        zone_area_pct = (bn[2] - bn[0]) * (bn[3] - bn[1])
                        if zone_area_pct > 0.15:  # skip if covers > 15% of page
                            logger.debug("[GEMINI-UPLOAD] Skipping oversized stall zone (%.1f%% page area)", zone_area_pct * 100)
                            continue
                        all_annotations.append(_region_to_annotation(zone))
                        text_layer_hit = True
                    if stall_zones:
                        logger.info("[GEMINI-UPLOAD] Page %d: %d stall zones from text layer",
                                    page_num, len(stall_zones))

                # ── STEP 1b: Direct text-block search ────────────────────────────────
                # For generic prompts (room names, equipment labels, etc.) that
                # build_regions() doesn't classify, search pg_blocks directly for any
                # block whose text contains the prompt keywords. This gives pixel-perfect
                # coordinates for any labeled element in the drawing.
                if not text_layer_hit and kws:
                    # Extract content words (strip action verbs, stopwords) for matching.
                    # Use ALL-match when >= 2 content words to avoid "room" alone matching
                    # every room label in the drawing.
                    content_kws = _content_keywords(user_prompt)
                    use_all_match = len(content_kws) >= 2
                    for blk in pg_blocks:
                        txt = blk.get("text", "").lower()
                        if use_all_match:
                            if not all(kw in txt for kw in content_kws):
                                continue
                        else:
                            if not any(kw in txt for kw in kws):
                                continue
                        bpt = blk.get("bbox_pt")
                        if not bpt or len(bpt) < 4:
                            continue
                        bx0, by0, bx1, by1 = bpt
                        if bx1 <= bx0 or by1 <= by0:
                            continue
                        # Skip schedule/legend entries (tiny height, bottom 30% of sheet)
                        blk_h_pt = by1 - by0
                        y_ctr_norm = ((by0 + by1) / 2) / page_h_pt if page_h_pt else 0
                        if blk_h_pt < 25 and y_ctr_norm > 0.70:
                            continue
                        bnorm = blk.get("bbox_norm", [
                            round(bx0 / page_w_pt, 4), round(by0 / page_h_pt, 4),
                            round(bx1 / page_w_pt, 4), round(by1 / page_h_pt, 4),
                        ])
                        all_annotations.append({
                            "id": str(uuid.uuid4()),
                            "page": page_num,
                            "type": "Rectangle",
                            "bounds": {"x": bx0, "y": by0, "width": bx1 - bx0, "height": by1 - by0},
                            "severity": "Information",
                            "label": blk["text"].strip(),
                            "element": blk["text"].strip(),
                            "summary": blk["text"].strip(),
                            "comment": blk["text"].strip(),
                            "status": "pending",
                            "region_kind": "extraction",
                            "anchor_type": "direct",
                            "confidence": 0.88,
                            "not_covered": None,
                            "bbox_pt": [bx0, by0, bx1, by1],
                            "bbox_norm": bnorm,
                            "page_width_pt": round(page_w_pt, 2),
                            "page_height_pt": round(page_h_pt, 2),
                            "page_rotation_deg": page_rot,
                            "coords_are_post_rotation": True,
                        })
                        text_layer_hit = True
                        logger.info("[GEMINI-UPLOAD] Direct text match: '%s' on page %d",
                                    blk["text"].strip(), page_num)

                # ── STEP 2: Gemini visual detection — ONLY if text layer found nothing ──
                # Gemini's x_pct/y_pct coordinates are imprecise on large A0/A1 drawings;
                # they are a fallback for purely graphical elements with NO text labels.
                if not text_layer_hit:
                    logger.info("[GEMINI-UPLOAD] Page %d: no text-layer matches, running Gemini visual detection", page_num)
                    vision_zones = await _detect_parking_zones_with_vision(
                        img_path, page_num, page_w_pt, page_h_pt, user_prompt
                    )
                    all_annotations.extend(vision_zones)
                else:
                    logger.info("[GEMINI-UPLOAD] Page %d: text-layer found matches — skipping Gemini visual (avoids inaccurate coords)", page_num)

                # ── STEP 3: Anchor-based spec review — only when no user prompt ──
                # This pass finds compliance issues (errors/warnings) against specs;
                # skip it entirely for user-driven annotation requests.
                if not user_prompt.strip():
                    with open(img_path, "rb") as f:
                        img_bytes = f.read()
                    response = client.models.generate_content(
                        model=settings.gemini_vision_model,
                        contents=[
                            full_prompt,
                            genai_types.Part.from_bytes(data=img_bytes, mime_type="image/png"),
                        ],
                    )
                    raw_text = response.text if hasattr(response, "text") else ""
                    raw_items = _parse_gemini_json(raw_text)
                    fitz_page = doc[page_idx]
                    for item in raw_items:
                        resolved = resolve_anchor(item, fitz_page, pg_blocks, page_w_pt, page_h_pt)
                        if resolved:
                            resolved["page"] = page_num
                            all_annotations.append(resolved)

            except Exception as e:
                logger.error("[GEMINI-UPLOAD] Error on page %d: %s", page_num, e)
                continue

    doc.close()
    logger.info("[GEMINI-UPLOAD] upload=%s → %d annotations", upload_id, len(all_annotations))
    return all_annotations
