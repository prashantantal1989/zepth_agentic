"""
Dynamic extraction prompts for the document classifier pipeline.

Three document types are supported:
  layout_plan  — structural framing plan with individual beam labels (B1, B2…)
  beam_details — detail-sheet with title lines like "B131:230x600 / B134:(MIRROR)"
  etabs_export — ETABS model export with green section tags (B23.60.M35)

Usage (all Gemini calls):
  - temperature = 0
  - response_mime_type = "application/json"
  - pass the matching *_SCHEMA as response_schema

After calling Gemini with BEAM_DETAILS_PROMPT, run the post-processing below in Python:
  expand_beam_detail_groups(raw_tiles) -> dict[beam_id, {"size", "low_confidence"}]
"""

# ─────────────────────────────────────────────────────────────────────────────
# STEP 1 — CLASSIFIER (runs once per uploaded file, on page-1 image at 150 DPI)
# ─────────────────────────────────────────────────────────────────────────────

CLASSIFIER_PROMPT = """You are classifying a structural engineering drawing image.

Look at the overall layout and content. Decide which of these four document types this is:

  "layout_plan"  — A floor framing plan showing beam/column grid layout.
                   Beam labels scattered over the plan: "B3 (230x600)", "B17 (200x450)".
                   Typically has a plan view from above with grid lines, column marks (BC1 etc.).

  "beam_details" — A beam detail sheet showing multiple individual beam elevation drawings.
                   Each detail has a title line using the format:
                     B<num>:<W>x<D>          e.g. "B131:230x600"  (single detail)
                     B<num>,B<num>:(MIRROR)  e.g. "B134,B190:(MIRROR)" (grouped)
                     B<num>:(SIMILAR)        e.g. "B184:(SIMILAR)"
                   The sheet contains many such details arranged in a grid/table.

  "etabs_export" — ETABS structural model export.
                   Beam center lines (yellow/thin) tagged with section labels in the format
                   B<width_cm>.<depth_cm>.M<grade>  e.g. "B23.60.M35", "B20.45.M35".
                   No individual beam numbers (B1, B2…) — only section type tags.
                   Red filled rectangles = shear walls.

  "unknown"      — Cannot be classified as any of the above.

Also extract the title block information if visible.

OUTPUT strict JSON only (no markdown):
{
  "doc_type":   "layout_plan",
  "drawing_no": "B-207",
  "revision":   "R0",
  "title":      "TYPICAL FLOOR LAYOUT & DETAILS",
  "confidence": "high"
}

Use "confidence": "low" if you are uncertain about the doc_type."""


CLASSIFIER_SCHEMA = {
    "type": "object",
    "properties": {
        "doc_type":   {"type": "string", "enum": ["layout_plan", "beam_details", "etabs_export", "unknown"]},
        "drawing_no": {"type": "string"},
        "revision":   {"type": "string"},
        "title":      {"type": "string"},
        "confidence": {"type": "string", "enum": ["high", "low"]},
    },
    "required": ["doc_type", "confidence"],
}


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2a — LAYOUT PLAN EXTRACTOR (one call per tile, at 300 DPI)
# Identical to PASS1_DETECTION_PROMPT — reuse existing beam_extraction_prompts.py
# ─────────────────────────────────────────────────────────────────────────────

# NOTE: Import from beam_extraction_prompts to stay DRY:
#   from backend.services.beam_extraction_prompts import (
#       PASS1_DETECTION_PROMPT as LAYOUT_PLAN_PROMPT,
#       PASS1_RESPONSE_SCHEMA   as LAYOUT_PLAN_SCHEMA,
#   )
# Defined here as aliases for documentation purposes.
LAYOUT_PLAN_PROMPT = None   # resolved at import time in the integration code
LAYOUT_PLAN_SCHEMA = None   # resolved at import time in the integration code


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2b — BEAM DETAILS EXTRACTOR (one call per tile, at 300 DPI)
#
# Grammar of a beam detail title line (B-207A style):
#   B<num>[letter]:<W>x<D>                   simple     e.g. B131:230x600
#   B<num>[letter]:<W>~<W2>x<D>             tapered    e.g. B1:400~150x600
#   B<num>[letter]:<W>x<D1>/<D2>            stepped    e.g. B177:200x600/400
#   B<n>,B<n>,...:(MIRROR)                   mirror group (same size as PREVIOUS primary)
#   B<n>,...:(SIMILAR)                       similar group (same size as PREVIOUS primary)
#   MB<n>:<W>x<D>                            mid-landing beam (treat as normal)
#   (CANTILEVER) tag is irrelevant for size — ignore it
#
# Post-processing (Python, NOT Gemini):
#   expand_beam_detail_groups(raw) handles group expansion.
# ─────────────────────────────────────────────────────────────────────────────

BEAM_DETAILS_PROMPT = """You are reading a structural beam DETAILS SHEET.
This sheet shows many individual beam elevation drawings arranged in a grid.
Each drawing has a short title line directly above or below it.

YOUR TASK: Find every title line in this tile and extract it.

TITLE LINE FORMATS:
  Primary beam (size stated):
    B131:230x600          → primary_id="B131",  size="230x600"
    B1:400~150x600        → primary_id="B1",    size="400~150x600"   (tapered)
    B177:200x600/400      → primary_id="B177",  size="200x600/400"   (stepped)
    MB3:230x600           → primary_id="MB3",   size="230x600"       (mid-landing)

  Group line — these beams share the size of the IMMEDIATELY PRECEDING primary title:
    B134,B190:(MIRROR)    → mirror_ids=["B134","B190"]
    B184:(SIMILAR)        → similar_ids=["B184"]
    B134,B190,B198:(MIRROR) → mirror_ids=["B134","B190","B198"]

RULES:
1. Report ONLY what you can see in this tile. Do NOT infer or complete sequences.
2. Read ALL digits exactly. B131 and B137 are different beams.
3. For group lines, the size field MUST be empty string "" — do NOT copy a size.
   The Python post-processor will resolve the size from the preceding primary.
4. If a title is partially cut by the tile edge, still report it with cut_by_edge=true.
5. Ignore cantilever notes, section markers (A-A, B-B), and structural section symbols.
6. If any part of the ID or size is illegible, put your best reading in raw_text.

OUTPUT strict JSON array only (no markdown):
[
  {
    "primary_id":  "B131",
    "size":        "230x600",
    "mirror_ids":  [],
    "similar_ids": [],
    "stepped":     false,
    "cut_by_edge": false,
    "raw_text":    "B131:230x600",
    "bbox":        {"x": 0, "y": 0, "w": 0, "h": 0}
  },
  {
    "primary_id":  "",
    "size":        "",
    "mirror_ids":  ["B134", "B190"],
    "similar_ids": [],
    "stepped":     false,
    "cut_by_edge": false,
    "raw_text":    "B134,B190:(MIRROR)",
    "bbox":        {"x": 0, "y": 0, "w": 0, "h": 0}
  }
]
Return [] if no beam detail title lines are visible in this tile."""


BEAM_DETAILS_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "primary_id":  {"type": "string"},
            "size":        {"type": "string"},
            "mirror_ids":  {"type": "array", "items": {"type": "string"}},
            "similar_ids": {"type": "array", "items": {"type": "string"}},
            "stepped":     {"type": "boolean"},
            "cut_by_edge": {"type": "boolean"},
            "raw_text":    {"type": "string"},
            "bbox": {
                "type": "object",
                "properties": {
                    "x": {"type": "integer"},
                    "y": {"type": "integer"},
                    "w": {"type": "integer"},
                    "h": {"type": "integer"},
                },
                "required": ["x", "y", "w", "h"],
            },
        },
        "required": ["primary_id", "size", "mirror_ids", "similar_ids",
                     "stepped", "cut_by_edge", "raw_text", "bbox"],
    },
}


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2c — ETABS EXPORT EXTRACTOR
# Identical to REFERENCE_EXTRACTION_PROMPT — reuse existing beam_extraction_prompts.py
# ─────────────────────────────────────────────────────────────────────────────

# NOTE: Import from beam_extraction_prompts to stay DRY:
#   from backend.services.beam_extraction_prompts import (
#       REFERENCE_EXTRACTION_PROMPT as ETABS_EXPORT_PROMPT,
#       REFERENCE_RESPONSE_SCHEMA   as ETABS_EXPORT_SCHEMA,
#   )
ETABS_EXPORT_PROMPT = None   # resolved at import time
ETABS_EXPORT_SCHEMA = None   # resolved at import time


# ─────────────────────────────────────────────────────────────────────────────
# Python post-processor for BEAM_DETAILS tiles
# Call this after collecting all raw tile results (merged across tiles).
# ─────────────────────────────────────────────────────────────────────────────

def expand_beam_detail_groups(raw_entries: list[dict]) -> dict:
    """
    Expand a flat list of BEAM_DETAILS_PROMPT output entries into a
    {beam_id: {"size": str, "low_confidence": bool}} dict.

    Rules:
    - A primary entry (primary_id != "") defines the size for itself and any
      immediately following group entries (mirror_ids / similar_ids).
    - If the same beam_id appears under two primaries with DIFFERENT sizes,
      keep the first and set low_confidence=True on that entry.
    - Group lines that have no preceding primary (orphaned) are skipped with a warning.
    - Stepped sizes (e.g. "200x600/400") are kept as-is; comparison_engine
      will handle them as a special case (both sides stepped → consistent).
    """
    import logging
    _log = logging.getLogger(__name__)

    result: dict[str, dict] = {}
    current_primary_size: str | None = None

    def _add(beam_id: str, size: str, low_conf: bool = False) -> None:
        beam_id = beam_id.strip()
        if not beam_id:
            return
        if beam_id in result:
            existing = result[beam_id]["size"]
            if _norm_size(existing) != _norm_size(size):
                _log.warning(
                    "Beam %s appears under two titles with different sizes: "
                    "%s (kept) vs %s (ignored, low_confidence=True)",
                    beam_id, existing, size,
                )
                result[beam_id]["low_confidence"] = True
            # Keep first occurrence
        else:
            result[beam_id] = {"size": size, "low_confidence": low_conf}

    for entry in raw_entries:
        pid  = (entry.get("primary_id") or "").strip()
        size = (entry.get("size") or "").strip()
        mirrors  = [i.strip() for i in (entry.get("mirror_ids")  or []) if i.strip()]
        similars = [i.strip() for i in (entry.get("similar_ids") or []) if i.strip()]

        if pid and size:
            # Primary entry
            current_primary_size = size
            _add(pid, size)
            for mid in mirrors:
                _add(mid, size)
            for sid in similars:
                _add(sid, size)
        elif mirrors or similars:
            # Group-only line: borrow size from last primary
            if current_primary_size is None:
                _log.warning("Orphaned group line (no preceding primary): %s", entry.get("raw_text", ""))
                continue
            for mid in mirrors:
                _add(mid, current_primary_size)
            for sid in similars:
                _add(sid, current_primary_size)
        # else: entry is empty noise — skip

    return result


def _norm_size(s: str) -> str:
    """Normalise a size string for comparison: strip spaces, lowercase, replace '×' with 'x'."""
    return s.strip().lower().replace("×", "x").replace(" ", "")
