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
from backend.services.drawing_processor import extract_page_blocks, pdf_pages_to_images

logger = logging.getLogger(__name__)

# ── Gemini prompt ─────────────────────────────────────────────────────────────

_GEMINI_PROMPT = """You are a professional construction document reviewer specializing in engineering drawings and submittals.

Analyze this drawing/submittal page and identify ALL issues, including:
- Missing or illegible labels, tags, dimensions, or callouts
- Code compliance concerns or standard violations
- Incomplete specifications or details
- Discrepancies or inconsistencies
- Missing revision marks or title block information
- Any other concerns a project engineer should review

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
5. Maximum 15 findings per page.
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


# ── Main analyzer ─────────────────────────────────────────────────────────────

def analyze_submittal_with_gemini(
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

                page_annotations = _parse_gemini_json(raw_text)
                logger.info("[GEMINI-ANALYZER] Page %d: %d anchors from Gemini",
                            page_num, len(page_annotations))

                fitz_page = doc[page_idx]  # live page for ink-density check
                resolved_count = 0
                for ann in page_annotations:
                    # Resolve anchors → exact bbox from text layer (+ ink-density check)
                    bbox = resolve_anchor(ann, pg_blocks, page_w_pt, page_h_pt, page=fitz_page)
                    if bbox is None:
                        logger.info("[GEMINI-ANALYZER] Page %d — dropped (unresolved anchor or blank paper): %s",
                                    page_num, ann.get("label", "?"))
                        continue

                    x0, y0, x1, y1 = bbox

                    severity = ann.get("severity", "Information")
                    if severity not in ("Error", "Warning", "Information"):
                        severity = "Information"

                    svl = ann.get("subject_vs_label", "subject")
                    if svl not in ("subject", "label_only"):
                        svl = "subject"

                    raw_confidence = ann.get("confidence", 0.7)
                    try:
                        confidence = max(0.0, min(1.0, float(raw_confidence)))
                    except (TypeError, ValueError):
                        confidence = 0.7

                    not_covered = ann.get("not_covered") or None
                    label = ann.get("label", "")
                    summary = ann.get("summary", "")

                    all_annotations.append({
                        "id": str(uuid.uuid4()),
                        "page": page_num,
                        "type": "Rectangle",
                        # Syncfusion viewer fields
                        "bounds": {"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0},
                        "severity": severity,
                        "label": label,
                        "element": label,        # backwards compat
                        "summary": summary,
                        "comment": summary,      # backwards compat
                        "status": "pending",
                        # Spec-compliant region fields
                        "region_kind": "finding",
                        "anchor_object_ids": ann.get("anchor_object_ids") or [],
                        "anchor_text": ann.get("anchor_text") or [],
                        "anchor_tag": ann.get("anchor_tag"),
                        "anchor_view": ann.get("anchor_view"),
                        "subject_vs_label": svl,
                        "subject_description": ann.get("subject_description"),
                        "member_ids": ann.get("anchor_object_ids") or [],
                        "anchor_type": "proxy" if svl == "label_only" else "direct",
                        "confidence": round(confidence, 3),
                        "not_covered": not_covered,
                        "bbox_pt": [x0, y0, x1, y1],
                        "bbox_norm": [
                            round(x0 / page_w_pt, 4),
                            round(y0 / page_h_pt, 4),
                            round(x1 / page_w_pt, 4),
                            round(y1 / page_h_pt, 4),
                        ],
                        "page_width_pt": round(page_w_pt, 2),
                        "page_height_pt": round(page_h_pt, 2),
                        "page_rotation_deg": page_rot,
                        "coords_are_post_rotation": True,
                    })
                    resolved_count += 1

                logger.info("[GEMINI-ANALYZER] Page %d: %d/%d anchors resolved",
                            page_num, resolved_count, len(page_annotations))

            except Exception as e:
                logger.error("[GEMINI-ANALYZER] Error on page %d: %s", page_num, e)
                continue

        doc.close()  # close after all pages processed (kept open for ink-density checks)

    logger.info("[GEMINI-ANALYZER] Total annotations for submittal %d: %d",
                submittal_item_id, len(all_annotations))
    return all_annotations
