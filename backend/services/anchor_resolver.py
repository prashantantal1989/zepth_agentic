"""Deterministic anchor resolver for Gemini annotation findings.

Gemini Vision produces anchors (text strings, tags, block IDs) instead of
coordinate guesses. This module converts those anchors into exact bounding
boxes derived from the PyMuPDF text layer.

Resolution priority:
  1. anchor_object_ids  — look up blocks by id, union their bboxes
  2. anchor_text        — verbatim string match in block text (3-pass fuzzy)
  3. anchor_tag         — substring match in any block

If nothing resolves, returns None (region is dropped, not guessed).
"""
from __future__ import annotations

import logging
import re
import unicodedata

logger = logging.getLogger(__name__)

_EXPAND_PCT = 0.02   # 2% of shorter page side — matches drawing_processor.py


def _normalize(text: str) -> str:
    """Collapse whitespace and strip punctuation for fuzzy matching."""
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[\s\-–—/]+", " ", text)
    text = re.sub(r"[.,;:!?'\"]", "", text)
    return text.strip().lower()


def _union(bboxes: list[list[float]]) -> list[float]:
    x0 = min(b[0] for b in bboxes)
    y0 = min(b[1] for b in bboxes)
    x1 = max(b[2] for b in bboxes)
    y1 = max(b[3] for b in bboxes)
    return [x0, y0, x1, y1]


def _expand(bbox: list[float], page_w: float, page_h: float) -> list[float]:
    pad = _EXPAND_PCT * min(page_w, page_h)
    x0, y0, x1, y1 = bbox
    return [
        max(0.0, x0 - pad),
        max(0.0, y0 - pad),
        min(page_w, x1 + pad),
        min(page_h, y1 + pad),
    ]


def _ink_density_ok(bbox: list[float], page) -> bool:
    """Return False if the bbox is blank paper (no text words AND no vector paths).

    Uses the fitz Page object to inspect actual content inside the resolved rect.
    This kills empty-space boxes that the sanity-bounds check alone cannot catch.
    If page is None (e.g. called from tests without a live page), always returns True.
    """
    if page is None:
        return True
    try:
        x0, y0, x1, y1 = bbox
        # Any text words present → not blank
        words = page.get_text("words", clip=(x0, y0, x1, y1))
        if words:
            return True
        # Any vector path intersecting the rect → not blank
        for d in page.get_drawings():
            r = d["rect"]
            if r.x0 < x1 and r.x1 > x0 and r.y0 < y1 and r.y1 > y0:
                return True
        return False  # blank paper — drop
    except Exception:
        return True  # never drop on error


def _validate(bbox: list[float], page_w: float, page_h: float) -> bool:
    """Return False if the bbox fails sanity checks."""
    x0, y0, x1, y1 = bbox
    w = x1 - x0
    h = y1 - y0
    if w <= 0 or h <= 0:
        return False
    page_area = page_w * page_h
    area = w * h
    area_pct = area / page_area if page_area > 0 else 0
    if area_pct < 0.003:
        return False   # < 0.3% of page — blank or single glyph
    if area_pct > 0.60:
        return False   # > 60% of page — too large, likely noise
    aspect = max(w, h) / min(w, h) if min(w, h) > 0 else 999
    if aspect > 10:
        return False   # extreme strip
    return True


def _view_y_range(anchor_view: str, blocks: list[dict]) -> tuple[float, float] | None:
    """Find the y-range (y0, y1) of the named view label block, ± 200pt buffer."""
    if not anchor_view:
        return None
    needle = _normalize(anchor_view)
    for b in blocks:
        if needle in _normalize(b["text"]):
            y0, y1 = b["bbox_pt"][1], b["bbox_pt"][3]
            return (max(0.0, y0 - 200), y1 + 200)
    return None


def _filter_by_view(blocks: list[dict], y_range: tuple[float, float] | None) -> list[dict]:
    if y_range is None:
        return blocks
    lo, hi = y_range
    return [b for b in blocks if b["bbox_pt"][1] >= lo and b["bbox_pt"][3] <= hi]


# ── Text matching ──────────────────────────────────────────────────────────────

def _match_text(needle: str, candidates: list[dict]) -> list[dict]:
    """Return blocks whose text contains the needle (3-pass fuzzy)."""
    # Pass 1: exact substring
    matches = [b for b in candidates if needle in b["text"]]
    if matches:
        return matches
    # Pass 2: case-insensitive
    nl = needle.lower()
    matches = [b for b in candidates if nl in b["text"].lower()]
    if matches:
        return matches
    # Pass 3: normalized (collapse whitespace/punctuation)
    nn = _normalize(needle)
    matches = [b for b in candidates if nn in _normalize(b["text"])]
    if matches:
        return matches
    # Pass 4: all words of needle present in block
    words = [w for w in nn.split() if len(w) >= 3]
    if words:
        matches = [b for b in candidates if all(w in _normalize(b["text"]) for w in words)]
    # Pass 5: SequenceMatcher ratio ≥ 0.75
    if not matches:
        from difflib import SequenceMatcher
        best_ratio, best_block = 0.0, None
        for b in candidates:
            ratio = SequenceMatcher(None, nn, _normalize(b["text"])).ratio()
            if ratio > best_ratio:
                best_ratio, best_block = ratio, b
        if best_ratio >= 0.75 and best_block:
            matches = [best_block]
            logger.debug("[RESOLVER] SequenceMatcher ratio %.2f matched %r", best_ratio, best_block["text"][:40])
    return matches


# ── Public resolver ────────────────────────────────────────────────────────────

def resolve(
    anchor: dict,
    blocks: list[dict],
    page_w: float,
    page_h: float,
    page=None,
) -> list[float] | None:
    """Resolve an anchor dict to [x0, y0, x1, y1] in PDF points, or None.

    anchor keys used:
      anchor_object_ids  list[str]   block IDs from extraction pass
      anchor_text        list[str]   verbatim strings as they appear on sheet
      anchor_tag         str         tag/mark (SL10, B13, C1)
      anchor_view        str         view label to restrict search

    page: optional fitz.Page — used for ink-density blank-paper check.
    """
    anchor_view = anchor.get("anchor_view") or ""
    y_range = _view_y_range(anchor_view, blocks)

    collected_bboxes: list[list[float]] = []

    # ── Priority 1: anchor_object_ids ─────────────────────────────────────────
    ids = anchor.get("anchor_object_ids") or []
    if ids:
        id_set = set(ids)
        id_blocks = [b for b in blocks if b["id"] in id_set]
        if id_blocks:
            collected_bboxes.extend(b["bbox_pt"] for b in id_blocks)
            logger.debug("[RESOLVER] anchor_object_ids resolved %d blocks", len(id_blocks))

    # ── Priority 2: anchor_text ───────────────────────────────────────────────
    anchor_texts = anchor.get("anchor_text") or []
    if isinstance(anchor_texts, str):
        anchor_texts = [anchor_texts]

    for needle in anchor_texts:
        if not needle:
            continue
        candidates = _filter_by_view(blocks, y_range)
        matched = _match_text(needle, candidates)
        if matched:
            collected_bboxes.extend(b["bbox_pt"] for b in matched)
            logger.debug("[RESOLVER] anchor_text %r resolved %d blocks", needle[:40], len(matched))
        else:
            logger.debug("[RESOLVER] anchor_text %r — no match", needle[:40])

    # ── Priority 3: anchor_tag ────────────────────────────────────────────────
    if not collected_bboxes:
        anchor_tag = anchor.get("anchor_tag") or ""
        if anchor_tag:
            candidates = _filter_by_view(blocks, y_range)
            tag_blocks = [b for b in candidates if anchor_tag in b["text"]]
            if tag_blocks:
                collected_bboxes.extend(b["bbox_pt"] for b in tag_blocks[:3])  # cap at 3
                logger.debug("[RESOLVER] anchor_tag %r resolved %d blocks", anchor_tag, len(tag_blocks))

    if not collected_bboxes:
        return None

    # Union all collected bboxes → expand → validate
    bbox = _union(collected_bboxes)
    bbox = _expand(bbox, page_w, page_h)

    # Enforce minimum size: at least 20pt wide, 10pt tall
    if bbox[2] - bbox[0] < 20:
        bbox[2] = min(page_w, bbox[0] + 20)
    if bbox[3] - bbox[1] < 10:
        bbox[3] = min(page_h, bbox[1] + 10)

    if not _validate(bbox, page_w, page_h):
        logger.debug("[RESOLVER] bbox failed validation: %s (page %.0fx%.0f)", bbox, page_w, page_h)
        return None

    if not _ink_density_ok(bbox, page):
        logger.info("[RESOLVER] bbox dropped (blank paper — no text or vector paths): %s", bbox)
        return None

    return [round(v, 2) for v in bbox]
