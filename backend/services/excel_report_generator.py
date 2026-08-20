"""
Excel comparison report generator.

Loads cached result.json for one or two uploaded drawings, calls GPT-4o
to produce a structured comparison, then builds a multi-sheet .xlsx
workbook with openpyxl matching the audit-report format.
"""

from __future__ import annotations

import json
import logging
import io
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# openpyxl colour constants
# ---------------------------------------------------------------------------
_NAVY   = "0A1628"
_TEAL   = "0891B2"
_WHITE  = "FFFFFF"
_RED_BG = "FEE2E2"
_RED_FG = "991B1B"
_AMB_BG = "FEF3C7"
_AMB_FG = "92400E"
_BLU_BG = "DBEAFE"
_BLU_FG = "1E3A8A"
_GRN_BG = "D1FAE5"
_GRN_FG = "065F46"
_ALT_BG = "F8FAFC"
_HDR_BG = "1E293B"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load(upload_id: str) -> Optional[dict]:
    from backend.services.drawing_processor import load_processing_result
    return load_processing_result(upload_id)


def _context(result: dict) -> str:
    """Compact text context for the LLM — uses structured JSON when available (no truncation)."""
    parts: list[str] = [f"Filename: {result.get('filename', 'unknown')}"]

    for pg in (result.get("text_pages") or []):
        t = (pg.get("text") or "").strip()
        if t:
            # No truncation — structural drawings can have 200+ beam labels spread across the page
            parts.append(f"[Page {pg['page']} text]\n{t}")

    for tbl in (result.get("tables") or [])[:10]:
        rows = tbl.get("table") or []
        if rows:
            parts.append(f"[Table on page {tbl['page']}]\n" +
                         "\n".join(" | ".join(str(c) for c in row) for row in rows[:500]))

    for va in (result.get("vision_analyses") or []):
        structured = va.get("structured") or {}
        if structured and not structured.get("_raw"):
            # Use structured JSON — full data, no truncation
            lines = [f"[Structured extraction page {va['page']}]"]
            if structured.get("page_type"):
                lines.append(f"Page type: {structured['page_type']}")
            if structured.get("materials"):
                m = {k: v for k, v in structured["materials"].items() if v}
                if m:
                    lines.append(f"Materials: {m}")
            beams = structured.get("beams") or []
            if beams:
                # Include beams even if size is null — the LLM can still use the beam ID for matching
                beam_strs = [
                    f"{b['id']}={b['size']}" if b.get("size") else b['id']
                    for b in beams if b.get("id")
                ]
                lines.append(f"Beams ({len(beams)} total): " + ", ".join(beam_strs))
            cols = structured.get("columns") or []
            if cols:
                col_strs = [f"{c['id']}={c['size']}" for c in cols if c.get("id") and c.get("size")]
                lines.append(f"Columns ({len(cols)} total): " + ", ".join(col_strs))
            slabs = structured.get("slabs") or []
            if slabs:
                slab_strs = [f"{s['id']}=thk{s.get('thickness','?')}" for s in slabs if s.get("id")]
                lines.append(f"Slabs ({len(slabs)} total): " + ", ".join(slab_strs))
            parts.append("\n".join(lines))
        else:
            # Fallback to formatted analysis text
            a = (va.get("analysis") or "").strip()
            if a:
                parts.append(f"[Vision analysis page {va['page']}]\n{a[:8000]}")

    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# GPT-4o comparison call
# ---------------------------------------------------------------------------

_COMPARISON_PROMPT = """\
You are a structural engineering document reviewer specializing in concrete building structures.

You have been given extracted content from TWO drawings:
- DRAWING A: a construction/architectural drawing with individual beam labels (e.g. B1, B2, B3...)
  and their cross-sectional sizes expressed as width×depth in mm (e.g. 230×600).
- DRAWING B: an ETABS structural model output that lists beam SECTION TYPES, not individual beam IDs.
  The ETABS section tag naming convention uses EITHER dots OR commas as separators:
    B{Width_cm}.{Depth_cm}.{ConcreteGrade}  (dot format)
    B{Width_cm},{Depth_cm},{ConcreteGrade}  (comma format — same meaning, different separator)
  Examples (dot format):
    B23.60.M35  → 230 mm × 600 mm beam, concrete grade M35
    B20.45.M35  → 200 mm × 450 mm beam, concrete grade M35
    B30.60.M35  → 300 mm × 600 mm beam, concrete grade M35
    B20.60.M35  → 200 mm × 600 mm beam, concrete grade M35
  Examples (comma format — identical meaning):
    B23,60,M35  → 230 mm × 600 mm beam, concrete grade M35
    B20,45,M35  → 200 mm × 450 mm beam, concrete grade M35
    B30,60,M35  → 300 mm × 600 mm beam, concrete grade M35
    B20,40,M35  → 200 mm × 400 mm beam, concrete grade M35

NOTE: If Drawing B is NOT an ETABS model (e.g. it is also an architectural drawing with beam IDs),
ignore the ETABS naming convention and compare elements by their numeric labels and sizes directly.

Your task — compare EVERY beam in Drawing A against Drawing B:
1. Decode all Drawing B ETABS section tags into width × depth dimensions (if applicable).
2. For EACH individual beam in Drawing A (list them ALL, do not group or skip any):
   a. Identify its size (width × depth).
   b. Find the best-matching element or section type in Drawing B.
   c. Classify as one of:
      - "inconsistent"       : The size in Drawing A does NOT match the reference dimension
                               (e.g. Drawing A shows B3=230×450 but ETABS B20.45.M35 = 200×450)
      - "review"             : Section shape difference requires designer confirmation
                               (e.g. tapered beam "400-150×600" in Drawing A vs prismatic "300×600" in ETABS)
      - "could_not_correlate": This beam's size does not appear in any section type in Drawing B
                               (e.g. Drawing A has B4=400×920 but no 400×920 section exists in Drawing B)
      - "consistent"         : The Drawing A size exactly matches the reference section dimensions

CRITICAL RULES — READ ALL CAREFULLY:

RULE 1 — INDIVIDUAL LISTING (most important):
- The JSON output MUST contain ONE entry per beam label from Drawing A. No exceptions.
- If Drawing A has 110 beams (B1 through B209), your output MUST have 110 entries total.
- NEVER group beams by size. B6=230×600 and B7=230×600 are TWO separate entries, not one.
- NEVER skip a beam. If you are running out of space, continue — do not truncate.
- Count your output entries before returning. If the count does not match Drawing A beam count, add the missing ones.

RULE 2 — ETABS TAG DECODING (mandatory math check before every comparison):
- ALWAYS compute the decoded size before comparing. The formula is EXACT:
  * First number × 10 = width in mm
  * Second number × 10 = depth in mm
  * The separator can be "." OR "," — treat them identically
  Examples (dot format):
  * B20.60.M35 → 20×10=200mm wide, 60×10=600mm deep → 200×600
  * B23.60.M35 → 23×10=230mm wide, 60×10=600mm deep → 230×600
  * B20.45.M35 → 20×10=200mm wide, 45×10=450mm deep → 200×450
  * B30.60.M35 → 30×10=300mm wide, 60×10=600mm deep → 300×600
  * B20.40.M35 → 20×10=200mm wide, 40×10=400mm deep → 200×400
  Examples (comma format — same math):
  * B20,60,M35 → 20×10=200mm wide, 60×10=600mm deep → 200×600
  * B23,60,M35 → 23×10=230mm wide, 60×10=600mm deep → 230×600
  * B20,45,M35 → 20×10=200mm wide, 45×10=450mm deep → 200×450
  * B30,60,M35 → 30×10=300mm wide, 60×10=600mm deep → 300×600
  * B20,40,M35 → 20×10=200mm wide, 40×10=400mm deep → 200×400
- After decoding, compare width AND depth separately. Both must match for "consistent".

RULE 3 — CLASSIFICATION LOGIC:
- "inconsistent": Drawing A size does NOT match decoded ETABS size on width OR depth.
  CORRECT: B3=230×450 vs B20.45.M35(decoded 200×450) → 230≠200 → INCONSISTENT
  WRONG:   B55=200×600 vs B20.60.M35(decoded 200×600) → both 200×600 → NOT inconsistent, mark CONSISTENT
- "review": Tapered/variable beams (e.g. "400-150×600") vs prismatic ETABS section → needs designer check.
- "could_not_correlate": Drawing A size has NO matching ETABS section (e.g. 230×2000, 400×920).
- "consistent": Drawing A width == decoded ETABS width AND Drawing A depth == decoded ETABS depth.

Return ONLY a valid JSON object (no markdown fences) with this structure:
{
  "summary": {
    "title": "<short comparison title>",
    "drawing_a": "<Drawing A filename>",
    "drawing_b": "<Drawing B filename>",
    "total_compared": <integer — total beams from Drawing A classified>
  },
  "inconsistent": [
    {
      "item": "<beam label e.g. B3>",
      "drawing_size": "<size from Drawing A e.g. 230x450>",
      "ref_tag": "<ETABS section tag e.g. B20.45.M35>",
      "ref_size": "<decoded size e.g. 200x450>",
      "deviation": "<description e.g. Width 230mm in drawing vs 200mm in ETABS>",
      "location": "<grid location if visible>",
      "verification": "Text match"
    }
  ],
  "review": [
    {
      "item": "<beam label>",
      "drawing_size": "<size in Drawing A>",
      "ref_tag": "<nearest ETABS tag>",
      "ref_size": "<ETABS size>",
      "remark": "<what needs to be confirmed>"
    }
  ],
  "could_not_correlate": [
    {
      "item": "<beam label>",
      "drawing_value": "<Drawing A size>",
      "ref_value": "not found in reference model",
      "remark": "<reason e.g. transfer beam with unique section not in ETABS>"
    }
  ],
  "consistent": [
    {
      "item": "<beam label>",
      "drawing_size": "<size>",
      "ref_tag": "<ETABS tag>",
      "ref_size": "<decoded size>",
      "verification": "Text match"
    }
  ]
}
"""

_SINGLE_DOC_PROMPT = """\
You are a structural engineering document reviewer.

You have been given extracted content from ONE drawing / document.

Extract ALL structural elements (beams, columns, slabs, walls, doors, rooms, grid lines, etc.) \
with their labels, sizes, and any relevant properties.

Return ONLY a valid JSON object (no markdown fences) with this structure:
{
  "summary": {
    "title": "<document title or drawing number>",
    "drawing_a": "<filename>",
    "drawing_b": null,
    "total_compared": 0
  },
  "inconsistent": [],
  "review": [],
  "could_not_correlate": [],
  "consistent": [],
  "elements": [
    {
      "category": "<Beams | Columns | Rooms | Doors | Slabs | Walls | Grids | Other>",
      "label": "<element label e.g. B18>",
      "size": "<dimensions e.g. 230x600>",
      "details": "<any other properties: reinforcement, grade, location, area>"
    }
  ]
}
"""


def _call_gemini(system_prompt: str, user_content: str) -> dict:
    from google import genai as _genai
    from google.genai import types as _types
    from backend.config import get_settings
    settings = get_settings()

    client = _genai.Client(api_key=settings.gemini_api_key)
    prompt = f"{system_prompt}\n\n{user_content}"
    response = client.models.generate_content(
        model=settings.gemini_vision_model,
        contents=prompt,
        config=_types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.1,
            max_output_tokens=65536,
        ),
    )
    raw = (response.text or "").strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    try:
        return json.loads(raw)
    except Exception:
        logger.error("Gemini comparison JSON parse failed: %s", raw[:200])
        return {}


# ---------------------------------------------------------------------------
# openpyxl workbook builder
# ---------------------------------------------------------------------------

def _make_fill(hex_color: str):
    from openpyxl.styles import PatternFill
    return PatternFill(start_color=hex_color, end_color=hex_color, fill_type="solid")


def _make_font(bold=False, color=_NAVY, size=10):
    from openpyxl.styles import Font
    return Font(bold=bold, color=color, size=size)


def _make_alignment(wrap=True, horizontal="left"):
    from openpyxl.styles import Alignment
    return Alignment(wrap_text=wrap, horizontal=horizontal, vertical="center")


def _col_width(ws, col_letter: str, width: float):
    ws.column_dimensions[col_letter].width = width


def _header_row(ws, row: int, values: list[str], bg: str = _HDR_BG):
    """Write a styled header row."""
    from openpyxl.styles import Border, Side
    thin = Side(style="thin", color="CCCCCC")
    border = Border(bottom=thin)
    for col_idx, val in enumerate(values, start=1):
        cell = ws.cell(row=row, column=col_idx, value=val)
        cell.fill = _make_fill(bg)
        cell.font = _make_font(bold=True, color=_WHITE, size=9)
        cell.alignment = _make_alignment(wrap=False, horizontal="center")
        cell.border = border
    ws.row_dimensions[row].height = 22


def _data_row(ws, row: int, values: list, alt: bool = False,
              bg_override: Optional[str] = None):
    from openpyxl.styles import Border, Side
    thin = Side(style="thin", color="EEEEEE")
    border = Border(bottom=thin)
    bg = bg_override or (_ALT_BG if alt else _WHITE)
    for col_idx, val in enumerate(values, start=1):
        cell = ws.cell(row=row, column=col_idx, value=val)
        cell.fill = _make_fill(bg)
        cell.font = _make_font(size=9)
        cell.alignment = _make_alignment()
        cell.border = border
    ws.row_dimensions[row].height = 18


def _title_banner(ws, title: str, col_count: int):
    """Big merged title banner at row 1."""
    from openpyxl.utils import get_column_letter
    ws.merge_cells(f"A1:{get_column_letter(col_count)}1")
    cell = ws["A1"]
    cell.value = title
    cell.fill = _make_fill(_NAVY)
    cell.font = _make_font(bold=True, color=_WHITE, size=13)
    cell.alignment = _make_alignment(wrap=False, horizontal="left")
    ws.row_dimensions[1].height = 30


def _subtitle(ws, row: int, text: str, col_count: int):
    from openpyxl.utils import get_column_letter
    ws.merge_cells(f"A{row}:{get_column_letter(col_count)}{row}")
    cell = ws[f"A{row}"]
    cell.value = text
    cell.font = _make_font(bold=False, color="475569", size=9)
    cell.alignment = _make_alignment(wrap=False, horizontal="left")
    ws.row_dimensions[row].height = 16


# ---------------------------------------------------------------------------
# Sheet builders
# ---------------------------------------------------------------------------

def _build_summary_sheet(wb, data: dict, filename_a: str, filename_b: Optional[str]):
    ws = wb.active
    ws.title = "Summary"

    summ = data.get("summary", {})
    title = summ.get("title") or "Drawing Comparison Report"
    n_inc = len(data.get("inconsistent") or [])
    n_rev = len(data.get("review") or [])
    _corr_rows = data.get("could_not_correlate") or []
    n_cor = len(_corr_rows)
    n_nd  = sum(1 for r in _corr_rows if "extraction gap" in (r.get("remark") or "").lower())
    n_verify = n_cor - n_nd
    n_con = len(data.get("consistent") or [])
    total = summ.get("total_compared") or (n_inc + n_rev + n_cor + n_con)

    # Banner
    _title_banner(ws, title, 3)
    ws.column_dimensions["A"].width = 35
    ws.column_dimensions["B"].width = 15
    ws.column_dimensions["C"].width = 30

    # Info rows — only show Reference model when a real ref doc was used
    ref_label = filename_b or (summ.get("drawing_b") if summ.get("drawing_b") not in (None, "null", "") else None)
    info = [("Drawing checked", filename_a or summ.get("drawing_a", ""))]
    if ref_label:
        info.append(("Reference model", ref_label))
    for r_offset, (label, val) in enumerate(info, start=3):
        ws.cell(row=r_offset, column=1, value=label).font = _make_font(bold=True, size=9)
        ws.cell(row=r_offset, column=2, value=val).font = _make_font(size=9)
        ws.row_dimensions[r_offset].height = 16

    # Results section header
    r = 6
    ws.cell(row=r, column=1, value="RESULTS").font = _make_font(bold=True, color=_TEAL, size=11)
    ws.row_dimensions[r].height = 20
    r += 1
    _header_row(ws, r, ["Category", "Count", "Sheet"])
    r += 1

    categories = [
        ("Inconsistent — drawing must be corrected", n_inc,   "A - Inconsistent"),
        ("Section-type differences — confirm intent", n_rev,  "B - Review"),
        ("Could not correlate — verify",              n_verify, "C - Verify"),
        ("Consistent — no action",                   n_con,   "D - Consistent"),
        ("Not detected on layout (extraction gaps)",  n_nd,   "NOT DETECTED - REASONS"),
        ("Total elements compared",                   total,  ""),
    ]
    for i, (cat, cnt, sheet) in enumerate(categories):
        bg = None
        if "Inconsistent" in cat:    bg = _RED_BG
        elif "Section-type" in cat:  bg = _AMB_BG
        elif "correlate" in cat:     bg = _BLU_BG
        elif "Consistent" in cat:    bg = _GRN_BG
        elif "Not detected" in cat:  bg = _AMB_BG
        _data_row(ws, r + i, [cat, cnt, sheet], bg_override=bg)
        if "Total" in cat:
            for c in range(1, 4):
                ws.cell(row=r + i, column=c).font = _make_font(bold=True, size=9)


def _build_inconsistent_sheet(wb, rows: list[dict], drawing_no_a: str = "", drawing_no_b: str = ""):
    ws = wb.create_sheet("A - Inconsistent")
    size_a = f"Layout Size ({drawing_no_a})" if drawing_no_a else "Drawing Size"
    size_b = f"Details Size ({drawing_no_b})" if drawing_no_b else "Ref Size (mm)"
    cols = ["Beam No.", size_a, "Ref Tag",
            size_b, "Nature of Deviation", "Location", "Verification", "Status"]
    widths = [12, 16, 18, 16, 40, 35, 22, 16]
    _title_banner(ws, "A. Inconsistent — drawing does not match reference", len(cols))
    _subtitle(ws, 2, "Reference taken as correct. Drawing must be corrected.", len(cols))
    _header_row(ws, 3, cols, bg=_HDR_BG)
    from string import ascii_uppercase
    col_letters = [ascii_uppercase[i] if i < 26 else "A" + ascii_uppercase[i-26] for i in range(len(cols))]
    for i, ltr in enumerate(col_letters):
        ws.column_dimensions[ltr].width = widths[i]
    for r_idx, row in enumerate(rows, start=4):
        vals = [
            row.get("item", ""),
            row.get("drawing_size", ""),
            row.get("ref_tag", ""),
            row.get("ref_size", ""),
            row.get("deviation", ""),
            row.get("location", ""),
            row.get("verification", ""),
            "Inconsistent",
        ]
        _data_row(ws, r_idx, vals, alt=(r_idx % 2 == 0))


def _build_review_sheet(wb, rows: list[dict]):
    ws = wb.create_sheet("B - Review")
    cols = ["Beam No.", "Drawing Size", "ETABS / Ref Tag", "Ref Size (mm)", "Remark / Action", "Status"]
    widths = [12, 16, 18, 16, 55, 14]
    _title_banner(ws, "B. Section-type differences — require confirmation, not straight errors", len(cols))
    _subtitle(ws, 2, "Model simplifies a varying section. Confirm intent with the structural consultant before release.", len(cols))
    _header_row(ws, 3, cols, bg=_HDR_BG)
    from string import ascii_uppercase
    col_letters = [ascii_uppercase[i] for i in range(len(cols))]
    for i, ltr in enumerate(col_letters):
        ws.column_dimensions[ltr].width = widths[i]
    for r_idx, row in enumerate(rows, start=4):
        vals = [
            row.get("item", ""),
            row.get("drawing_size", ""),
            row.get("ref_tag", ""),
            row.get("ref_size", ""),
            row.get("remark", ""),
            "Review",
        ]
        _data_row(ws, r_idx, vals, alt=(r_idx % 2 == 0), bg_override=(_AMB_BG if r_idx % 2 == 0 else None))


def _build_correlate_sheet(wb, rows: list[dict]):
    ws = wb.create_sheet("C - Verify")
    cols = ["Item", "Drawing Value", "Reference Value", "Remark / Action", "Status"]
    widths = [16, 25, 25, 50, 14]
    _title_banner(ws, "C. Items that could not be correlated — verify with structural consultant", len(cols))
    _subtitle(ws, 2, "These need a direct answer from the structural consultant.", len(cols))
    _header_row(ws, 3, cols, bg=_HDR_BG)
    from string import ascii_uppercase
    col_letters = [ascii_uppercase[i] for i in range(len(cols))]
    for i, ltr in enumerate(col_letters):
        ws.column_dimensions[ltr].width = widths[i]
    for r_idx, row in enumerate(rows, start=4):
        vals = [
            row.get("item", ""),
            row.get("drawing_value", ""),
            row.get("ref_value", ""),
            row.get("remark", ""),
            "Verify",
        ]
        _data_row(ws, r_idx, vals, alt=(r_idx % 2 == 0), bg_override=(_BLU_BG if r_idx % 2 == 0 else None))


def _build_consistent_sheet(wb, rows: list[dict], drawing_no_a: str = "", drawing_no_b: str = ""):
    ws = wb.create_sheet("D - Consistent")
    size_a = f"Layout Size ({drawing_no_a})" if drawing_no_a else "Drawing Size"
    size_b = f"Details Size ({drawing_no_b})" if drawing_no_b else "Ref Size (mm)"
    cols = ["Beam No.", size_a, "Ref Tag", size_b, "Verification", "Status"]
    widths = [12, 16, 18, 16, 25, 14]
    _title_banner(ws, "D. Elements where drawing agrees with reference", len(cols))
    _subtitle(ws, 2, "Sizes read from both drawings at the same physical member.", len(cols))
    _header_row(ws, 3, cols, bg=_HDR_BG)
    from string import ascii_uppercase
    col_letters = [ascii_uppercase[i] for i in range(len(cols))]
    for i, ltr in enumerate(col_letters):
        ws.column_dimensions[ltr].width = widths[i]
    for r_idx, row in enumerate(rows, start=4):
        vals = [
            row.get("item", ""),
            row.get("drawing_size", ""),
            row.get("ref_tag", ""),
            row.get("ref_size", ""),
            row.get("verification", ""),
            "Consistent",
        ]
        _data_row(ws, r_idx, vals, alt=(r_idx % 2 == 0), bg_override=(_GRN_BG if r_idx % 2 == 0 else None))


def _build_not_detected_sheet(wb, rows: list[dict]):
    """E sheet — beams that appear in the reference but were not detected on the main drawing."""
    ws = wb.create_sheet("NOT DETECTED - REASONS")
    cols = ["Beam / Item", "Where it appears", "Missed / unmatched because", "Category of cause", "Action"]
    widths = [14, 28, 55, 26, 30]
    _title_banner(ws, "E. Beams not detected on layout — require manual verification", len(cols))
    _subtitle(ws, 2, "These beam IDs appear in the reference document but were not found on the main drawing (likely extraction gaps).", len(cols))
    _header_row(ws, 3, cols, bg=_HDR_BG)
    from string import ascii_uppercase
    col_letters = [ascii_uppercase[i] for i in range(len(cols))]
    for i, ltr in enumerate(col_letters):
        ws.column_dimensions[ltr].width = widths[i]
    for r_idx, row in enumerate(rows, start=4):
        vals = [
            row.get("item", ""),
            "Reference drawing only",
            row.get("remark", "NOT DETECTED on main drawing (extraction gap)"),
            "Extraction gap",
            "Verify beam label exists on layout drawing",
        ]
        _data_row(ws, r_idx, vals, alt=(r_idx % 2 == 0), bg_override=(_AMB_BG if r_idx % 2 == 0 else None))


def _build_elements_sheet(wb, rows: list[dict], filename: str):
    """Single-doc mode: flat element extraction sheet."""
    ws = wb.create_sheet("Extracted Elements")
    cols = ["Category", "Label", "Size / Dimensions", "Details"]
    widths = [20, 16, 22, 65]
    _title_banner(ws, f"Extracted Elements — {filename}", len(cols))
    _header_row(ws, 2, cols, bg=_HDR_BG)
    from string import ascii_uppercase
    col_letters = [ascii_uppercase[i] for i in range(len(cols))]
    for i, ltr in enumerate(col_letters):
        ws.column_dimensions[ltr].width = widths[i]
    for r_idx, row in enumerate(rows, start=3):
        _data_row(ws, r_idx, [
            row.get("category", ""),
            row.get("label", ""),
            row.get("size", ""),
            row.get("details", ""),
        ], alt=(r_idx % 2 == 0))


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_comparison_excel(
    upload_id: str,
    ref_upload_id: Optional[str] = None,
    title: Optional[str] = None,
    project_info: Optional[str] = None,
) -> tuple[io.BytesIO, dict]:
    """
    Generate a structured comparison Excel report.

    Returns (BytesIO buffer, meta dict).
    meta keys: status, strategy, main_type, ref_type, main_drawing_no, ref_drawing_no

    The meta dict is passed to routes.py so it can add X-* response headers that
    the frontend reads to decide whether to show a warning banner.
    """
    from openpyxl import Workbook

    main_result = _load(upload_id)
    if not main_result:
        raise ValueError(f"No processed result found for upload_id={upload_id}")

    filename_a = main_result.get("filename", upload_id)

    if ref_upload_id:
        # ── Dynamic classification + extraction ──────────────────────────────
        ref_result = _load(ref_upload_id)
        filename_b = (ref_result or {}).get("filename", ref_upload_id)

        from backend.services.drawing_processor import get_upload_dir
        img_a = get_upload_dir(upload_id) / "page_1.png"
        img_b = get_upload_dir(ref_upload_id) / "page_1.png"

        if img_a.exists() and img_b.exists():
            logger.info("Dynamic comparison: %s vs %s", filename_a, filename_b)

            # Step 1: Classify both files (uses result.json cache)
            cls_a = _classify_upload(upload_id, main_result, img_a)
            cls_b = _classify_upload(ref_upload_id, ref_result or {}, img_b)
            main_type = cls_a.get("doc_type", "unknown")
            ref_type  = cls_b.get("doc_type", "unknown")
            logger.info("Classification: main=%s  ref=%s", main_type, ref_type)

            if main_type in ("unknown",) or cls_a.get("confidence") == "low":
                raise ValueError(
                    f"Main document '{filename_a}' could not be classified "
                    f"(doc_type={main_type}, confidence={cls_a.get('confidence')}). "
                    "Cannot run comparison."
                )
            if ref_type in ("unknown",) or cls_b.get("confidence") == "low":
                raise ValueError(
                    f"Reference document '{filename_b}' could not be classified "
                    f"(doc_type={ref_type}, confidence={cls_b.get('confidence')}). "
                    "Cannot run comparison."
                )

            # Step 2: Extract from each file using the correct extractor
            raw_main = _extract_by_type(upload_id, main_type, img_a)
            raw_ref  = _extract_by_type(ref_upload_id, ref_type, img_b)

            # Annotate provenance so contamination can be detected
            if isinstance(raw_main, list):
                for _item in raw_main:
                    _item["_source_doc"] = "main"
            elif isinstance(raw_main, dict):
                for _v in raw_main.values():
                    if isinstance(_v, dict):
                        _v["_source_doc"] = "main"

            if isinstance(raw_ref, list):
                for _item in raw_ref:
                    _item["_source_doc"] = "reference"
            elif isinstance(raw_ref, dict):
                for _v in raw_ref.values():
                    if isinstance(_v, dict):
                        _v["_source_doc"] = "reference"

            # Step 3: Normalize to uniform dicts
            from backend.services.comparison_engine import normalize
            main_dict = normalize(raw_main, main_type)
            ref_dict  = normalize(raw_ref,  ref_type)
            logger.info("Normalized: main=%d beams  ref=%d elements", len(main_dict), len(ref_dict))

            # Step 4: Compare (pure Python)
            from backend.services.comparison_engine import compare as _cmp
            data = _cmp(main_dict, ref_dict, main_type, ref_type,
                        filename_a=filename_a, filename_b=filename_b)

        else:
            # Fallback: text-context via Gemini (images missing — should be rare)
            logger.warning("Page images not found for %s or %s; falling back to text comparison",
                           upload_id, ref_upload_id)
            main_type = "layout_plan"
            ref_type  = "etabs_export"
            context_a = _context(main_result)
            context_b = _context(ref_result) if ref_result else ""
            user_content = (
                f"DRAWING A — {filename_a}\n\n{context_a}\n\n"
                f"{'='*80}\n\n"
                f"DRAWING B — {filename_b}\n\n{context_b}"
            )
            logger.info("Text-context comparison (no images): %s vs %s", filename_a, filename_b)
            raw_data = _call_gemini(_COMPARISON_PROMPT, user_content)
            # Wrap in compare-result shape so sheet builders work
            data = {
                "strategy": "size_class",
                "status":   "OK",
                "summary":  raw_data.get("summary", {}),
                "inconsistent":        raw_data.get("inconsistent", []),
                "review":              raw_data.get("review", []),
                "could_not_correlate": raw_data.get("could_not_correlate", []),
                "consistent":          raw_data.get("consistent", []),
            }
            cls_a = {"drawing_no": "", "doc_type": main_type}
            cls_b = {"drawing_no": "", "doc_type": ref_type}

        meta = {
            "status":         data.get("status", "OK"),
            "strategy":       data.get("strategy", "id_join"),
            "main_type":      main_type,
            "ref_type":       ref_type,
            "main_drawing_no": cls_a.get("drawing_no", ""),
            "ref_drawing_no":  cls_b.get("drawing_no", ""),
        }

        wb = Workbook()

        if data.get("strategy") == "none":
            # Guard fired: render red-banner-only workbook
            _build_not_parsed_sheet(wb, data.get("status", "REFERENCE NOT PARSED"), filename_a, filename_b)
        else:
            _build_summary_sheet(wb, data, filename_a, filename_b)
            # Patch sheet titles for size_class strategy
            if data.get("strategy") == "size_class":
                _patch_consistent_subtitle(wb, "NOT a per-member verification — size-class check only")
            _dno_a = meta.get("main_drawing_no", "")
            _dno_b = meta.get("ref_drawing_no", "")
            _build_inconsistent_sheet(wb, data.get("inconsistent") or [], _dno_a, _dno_b)
            _build_review_sheet(wb, data.get("review") or [])
            _build_correlate_sheet(wb, data.get("could_not_correlate") or [])
            _build_consistent_sheet(wb, data.get("consistent") or [], _dno_a, _dno_b)
            # NOT DETECTED sheet — extraction-gap beams from C sheet
            _not_detected = [
                r for r in (data.get("could_not_correlate") or [])
                if "extraction gap" in (r.get("remark") or "").lower()
            ]
            if _not_detected:
                _build_not_detected_sheet(wb, _not_detected)

    else:
        # Single-document extraction (unchanged)
        filename_b = None
        main_type  = "layout_plan"
        context_a  = _context(main_result)
        user_content = f"DRAWING — {filename_a}\n\n{context_a}"
        logger.info("Calling Gemini for single-doc Excel: %s", filename_a)
        data = _call_gemini(_SINGLE_DOC_PROMPT, user_content)
        meta = {"status": "OK", "strategy": "none", "main_type": main_type,
                "ref_type": "", "main_drawing_no": "", "ref_drawing_no": ""}

        wb = Workbook()
        _build_summary_sheet(wb, data, filename_a, filename_b)
        _build_elements_sheet(wb, data.get("elements") or [], filename_a)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf, meta


# ---------------------------------------------------------------------------
# Drawing-vs-Drawing review Excel (uses vision analysis data from result.json)
# ---------------------------------------------------------------------------

def _beams_from_result(result: dict) -> dict[str, str]:
    """Extract {beam_id: size_str} from vision_analyses in result.json."""
    beams: dict[str, str] = {}
    for va in (result.get("vision_analyses") or []):
        for b in ((va.get("structured") or {}).get("beams") or []):
            bid = (b.get("id") or "").strip().upper()
            size = (b.get("size") or "").strip()
            if bid and bid not in beams:
                beams[bid] = size
    return beams


def generate_drawing_review_excel(
    primary_upload_id: str,
    ref_upload_id: str,
    title: Optional[str] = None,
) -> tuple[io.BytesIO, dict]:
    """
    Generate a Drawing Review Excel report by comparing beam data already
    extracted by the vision analysis pipeline (result.json) for both uploads.

    Avoids running a second round of Gemini extraction — uses cached data only.
    Returns (BytesIO buffer, meta dict).
    """
    import re
    from openpyxl import Workbook

    primary_result = _load(primary_upload_id)
    if not primary_result:
        raise ValueError(f"No processed result for primary_upload_id={primary_upload_id}")
    ref_result = _load(ref_upload_id)
    if not ref_result:
        raise ValueError(f"No processed result for ref_upload_id={ref_upload_id}")

    filename_a = primary_result.get("filename", primary_upload_id)
    filename_b = ref_result.get("filename", ref_upload_id)

    primary_beams = _beams_from_result(primary_result)
    ref_beams     = _beams_from_result(ref_result)

    logger.info(
        "[DRAWING-REVIEW-EXCEL] primary=%s (%d beams)  ref=%s (%d beams)",
        filename_a, len(primary_beams), filename_b, len(ref_beams),
    )

    # ── Cross-reference by beam ID ───────────────────────────────────────────
    inconsistent: list[dict] = []
    review:       list[dict] = []
    correlate:    list[dict] = []
    consistent:   list[dict] = []

    all_ids = sorted(set(primary_beams) | set(ref_beams))

    for bid in all_ids:
        p_size = primary_beams.get(bid, "")
        r_size = ref_beams.get(bid, "")

        if bid in primary_beams and bid in ref_beams:
            # Normalize size strings for comparison (collapse whitespace, lowercase ×/x)
            def _norm(s: str) -> str:
                return re.sub(r"\s+", "", s).lower().replace("×", "x").replace("~", "-")

            p_norm = _norm(p_size)
            r_norm = _norm(r_size)

            if not p_size or not r_size:
                # One side has no size extracted — needs review
                review.append({
                    "item": bid,
                    "drawing_size": p_size or "(not extracted)",
                    "ref_tag": bid,
                    "ref_size": r_size or "(not extracted)",
                    "remark": "Size missing in one or both drawings — manual verification needed",
                })
            elif p_norm == r_norm:
                consistent.append({
                    "item": bid,
                    "drawing_size": p_size,
                    "ref_tag": bid,
                    "ref_size": r_size,
                    "verification": "Visual match",
                })
            else:
                # Check if it's a taper-vs-prismatic difference (review) or plain inconsistency
                is_taper = ("-" in p_size or "~" in p_size or "var" in p_size.lower()
                            or "-" in r_size or "~" in r_size or "var" in r_size.lower())
                if is_taper:
                    review.append({
                        "item": bid,
                        "drawing_size": p_size,
                        "ref_tag": bid,
                        "ref_size": r_size,
                        "remark": f"Section shape difference: primary={p_size} vs reference={r_size} — confirm with structural consultant",
                    })
                else:
                    inconsistent.append({
                        "item": bid,
                        "drawing_size": p_size,
                        "ref_tag": bid,
                        "ref_size": r_size,
                        "deviation": f"Primary: {p_size}  vs  Reference: {r_size}",
                        "location": "",
                        "verification": "Visual match",
                    })

        elif bid in primary_beams:
            # Present in primary only
            correlate.append({
                "item": bid,
                "drawing_value": p_size or "(no size)",
                "ref_value": "Not found in reference drawing",
                "remark": "Present in primary drawing only",
            })
        else:
            # Present in reference only
            correlate.append({
                "item": bid,
                "drawing_value": "Not in primary drawing",
                "ref_value": r_size or "(no size)",
                "remark": "Present in reference drawing only — may be extraction gap in primary",
            })

    # ── Gap detection — B-series and MB-series ───────────────────────────────
    b_nums:  set[int] = set()
    mb_nums: set[int] = set()
    for bid in primary_beams:
        m_b  = re.match(r"^B(\d+)$", bid)
        m_mb = re.match(r"^MB(\d+)$", bid)
        if m_b:  b_nums.add(int(m_b.group(1)))
        elif m_mb: mb_nums.add(int(m_mb.group(1)))

    not_detected_ids: list[str] = []
    if b_nums:
        for n in range(1, max(b_nums) + 1):
            if n not in b_nums:
                not_detected_ids.append(f"B{n}")
    if mb_nums:
        for n in range(1, max(mb_nums) + 1):
            if n not in mb_nums:
                not_detected_ids.append(f"MB{n}")

    # ── Build Excel ──────────────────────────────────────────────────────────
    total = len(inconsistent) + len(review) + len(correlate) + len(consistent)
    data = {
        "summary": {
            "title": title or f"Drawing Review: {filename_a} vs {filename_b}",
            "drawing_a": filename_a,
            "drawing_b": filename_b,
            "total_compared": total,
        },
        "inconsistent":        inconsistent,
        "review":              review,
        "could_not_correlate": correlate,
        "consistent":          consistent,
        "strategy": "id_join",
        "status":   "OK",
    }

    wb = Workbook()
    _build_summary_sheet(wb, data, filename_a, filename_b)
    _build_inconsistent_sheet(wb, inconsistent)
    _build_review_sheet(wb, review)
    _build_correlate_sheet(wb, correlate)
    _build_consistent_sheet(wb, consistent)

    # E-sheet — sequence gaps in primary drawing
    if not_detected_ids:
        nd_rows = [{"item": bid, "remark": "Sequence gap — beam ID missing from primary drawing extraction"} for bid in not_detected_ids]
        _build_not_detected_sheet(wb, nd_rows)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    meta = {
        "status": "OK",
        "strategy": "id_join",
        "main_type": "layout_plan",
        "ref_type": "layout_plan",
        "main_drawing_no": filename_a,
        "ref_drawing_no": filename_b,
        "primary_beam_count": len(primary_beams),
        "ref_beam_count": len(ref_beams),
        "inconsistent_count": len(inconsistent),
        "consistent_count": len(consistent),
    }
    logger.info(
        "[DRAWING-REVIEW-EXCEL] done: total=%d inconsistent=%d consistent=%d gaps=%d",
        total, len(inconsistent), len(consistent), len(not_detected_ids),
    )
    return buf, meta


# ---------------------------------------------------------------------------
# Drawing Review Excel from AI report markdown (matches page output exactly)
# ---------------------------------------------------------------------------

def generate_drawing_review_excel_from_report(
    review_text: str,
    primary_filename: str = "",
    ref_filename: str = "",
) -> tuple[io.BytesIO, dict]:
    """Generate a styled Excel report by parsing the Beam Cross-Reference table
    from the AI review report markdown text.

    This guarantees the Excel always matches what is displayed on screen.
    Returns (BytesIO buffer, meta dict).
    """
    import re
    from openpyxl import Workbook
    from string import ascii_uppercase

    # ── Parse all markdown tables ──────────────────────────────────────────────
    tables: list[dict] = []
    cur: dict | None = None
    for line in review_text.split("\n"):
        if not line.strip().startswith("|"):
            if cur:
                tables.append(cur)
                cur = None
            continue
        cells = [c.strip() for c in line.split("|")[1:-1]]
        if all(re.match(r"^[-: ]+$", c) for c in cells):
            continue  # separator row
        if cur is None:
            cur = {"header": cells, "rows": []}
        else:
            cur["rows"].append(cells)
    if cur:
        tables.append(cur)

    # ── Find the Beam Cross-Reference table ────────────────────────────────────
    beam_table = next(
        (t for t in tables
         if any(re.search(r"beam.?id", h, re.I) for h in t["header"])
         and any(re.match(r"^status$", h, re.I) for h in t["header"])),
        None,
    )
    if not beam_table:
        raise ValueError("Beam Cross-Reference table not found in the review report")

    header     = beam_table["header"]
    all_rows   = beam_table["rows"]
    status_idx = next(i for i, h in enumerate(header) if re.match(r"^status$", h, re.I))

    def _status(row: list[str]) -> str:
        return (row[status_idx] if status_idx < len(row) else "").upper()

    inconsistent = [r for r in all_rows if _status(r) == "INCONSISTENT"]
    consistent   = [r for r in all_rows if _status(r) == "CONSISTENT"]
    missing      = [r for r in all_rows if _status(r).startswith("MISSING")]

    # ── Build workbook ─────────────────────────────────────────────────────────
    wb = Workbook()

    # ── Summary sheet ──────────────────────────────────────────────────────────
    ws = wb.active
    ws.title = "Summary"

    title_text = f"Drawing Review: {primary_filename}" if primary_filename else "Drawing Review Report"
    _title_banner(ws, title_text, 3)
    ws.column_dimensions["A"].width = 38
    ws.column_dimensions["B"].width = 12
    ws.column_dimensions["C"].width = 22

    info_rows = []
    if primary_filename:
        info_rows.append(("Drawing checked", primary_filename))
    if ref_filename:
        info_rows.append(("Reference model", ref_filename))

    for r_offset, (label, val) in enumerate(info_rows, start=3):
        ws.cell(row=r_offset, column=1, value=label).font = _make_font(bold=True, size=9)
        ws.cell(row=r_offset, column=2, value=val).font = _make_font(size=9)
        ws.row_dimensions[r_offset].height = 16

    results_row = max(6, 3 + len(info_rows) + 1)
    ws.cell(row=results_row, column=1, value="RESULTS").font = _make_font(bold=True, color=_TEAL, size=11)
    ws.row_dimensions[results_row].height = 20

    hdr_row = results_row + 1
    _header_row(ws, hdr_row, ["Category", "Count", "Sheet"])

    categories = [
        ("Inconsistent — drawing must be corrected", len(inconsistent), "A. Inconsistent", _RED_BG),
        ("Missing elements",                          len(missing),      "Missing",         _BLU_BG),
        ("Consistent — no action",                   len(consistent),   "Consistent",      _GRN_BG),
    ]
    for i, (cat, cnt, sheet_name, bg) in enumerate(categories):
        _data_row(ws, hdr_row + 1 + i, [cat, cnt, sheet_name], bg_override=bg)

    total_row = hdr_row + 1 + len(categories) + 1
    _data_row(ws, total_row, ["Total beams reviewed", len(all_rows), ""])
    for c in range(1, 4):
        ws.cell(row=total_row, column=c).font = _make_font(bold=True, size=9)

    # ── Per-status sheet builder ───────────────────────────────────────────────
    col_widths_map = {
        "#": 6, "beam id": 12, "primary size": 16,
        "reference size": 16, "status": 24, "note": 45,
    }

    def _build_report_sheet(sheet_name: str, subtitle: str,
                            data_rows: list[list[str]], row_bg: str) -> None:
        ws_d = wb.create_sheet(sheet_name)
        _title_banner(ws_d, sheet_name, len(header))
        _subtitle(ws_d, 2, subtitle, len(header))
        _header_row(ws_d, 3, header)
        for i, h in enumerate(header):
            col_ltr = ascii_uppercase[i] if i < 26 else "A" + ascii_uppercase[i - 26]
            ws_d.column_dimensions[col_ltr].width = col_widths_map.get(h.lower(), 15)
        for r_idx, row_data in enumerate(data_rows, start=4):
            padded = row_data + [""] * max(0, len(header) - len(row_data))
            alt = r_idx % 2 == 0
            _data_row(ws_d, r_idx, padded, alt=alt,
                      bg_override=(row_bg if alt else None))

    _build_report_sheet(
        "A. Inconsistent",
        "Beams where dimensions differ between primary and reference drawings — must be corrected.",
        inconsistent,
        _RED_BG,
    )
    _build_report_sheet(
        "Consistent",
        "Beams that match between primary and reference drawings — no action required.",
        consistent,
        _GRN_BG,
    )
    _build_report_sheet(
        "Missing",
        "Beams present in one drawing but absent in the other.",
        missing,
        _BLU_BG,
    )

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    meta = {
        "total": len(all_rows),
        "inconsistent": len(inconsistent),
        "consistent": len(consistent),
        "missing": len(missing),
    }
    logger.info(
        "[DRAWING-REVIEW-EXCEL-FROM-REPORT] done: total=%d inconsistent=%d consistent=%d missing=%d",
        meta["total"], meta["inconsistent"], meta["consistent"], meta["missing"],
    )
    return buf, meta


# ─────────────────────────────────────────────────────────────────────────────
# Dynamic classification helpers
# ─────────────────────────────────────────────────────────────────────────────

def _classify_upload(upload_id: str, result: dict, img_path) -> dict:
    """
    Classify the document type for an upload, caching the result in result.json.

    Returns the classification dict:
      {doc_type, drawing_no, revision, title, confidence}
    """
    from pathlib import Path

    cached = result.get("classification")
    if cached and cached.get("doc_type") not in (None, "unknown") and cached.get("confidence") != "low":
        logger.info("Using cached classification for %s: %s", upload_id, cached.get("doc_type"))
        return cached

    logger.info("Classifying %s using page-1 image %s", upload_id, img_path)
    from backend.services.dynamic_extraction_prompts import CLASSIFIER_PROMPT, CLASSIFIER_SCHEMA
    from google import genai as _genai
    from google.genai import types as _types
    from backend.config import get_settings
    import base64

    settings = get_settings()
    img_bytes = Path(img_path).read_bytes()
    img_b64   = base64.b64encode(img_bytes).decode()

    client = _genai.Client(api_key=settings.gemini_api_key)
    response = client.models.generate_content(
        model=settings.gemini_vision_model,
        contents=[
            {"role": "user", "parts": [
                {"text": CLASSIFIER_PROMPT},
                {"inline_data": {"mime_type": "image/png", "data": img_b64}},
            ]},
        ],
        config=_types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=CLASSIFIER_SCHEMA,
            temperature=0,
        ),
    )
    import json as _json
    raw = (response.text or "").strip()
    try:
        classification = _json.loads(raw)
    except Exception:
        logger.error("Classifier JSON parse failed: %s", raw[:300])
        classification = {"doc_type": "unknown", "confidence": "low"}

    # Cache in result.json
    result["classification"] = classification
    _save_result_json(upload_id, result)
    logger.info("Classified %s → %s (confidence=%s)", upload_id,
                classification.get("doc_type"), classification.get("confidence"))
    return classification


def _save_result_json(upload_id: str, result: dict) -> None:
    """Persist an updated result dict back to result.json."""
    import json as _json
    from backend.services.drawing_processor import get_upload_dir
    path = get_upload_dir(upload_id) / "result.json"
    try:
        path.write_text(_json.dumps(result, indent=2), encoding="utf-8")
    except Exception as exc:
        logger.warning("Could not save result.json for %s: %s", upload_id, exc)


def _extract_by_type(upload_id: str, doc_type: str, img_path) -> list | dict:
    """
    Route to the correct Gemini extractor based on doc_type.

    Returns:
      layout_plan  → list of beam dicts (from extract_beams_from_page)
      beam_details → dict {beam_id: {size, low_confidence}} (already normalised)
      etabs_export → list of section tag dicts (from extract_reference_sections)
    """
    if doc_type == "layout_plan":
        from backend.services.beam_extractor import extract_beams_from_page
        return extract_beams_from_page(img_path)

    elif doc_type == "beam_details":
        return _extract_beam_details_tiled(upload_id, img_path)

    elif doc_type == "etabs_export":
        from backend.services.beam_extractor import extract_reference_sections
        return extract_reference_sections(img_path)

    else:
        logger.warning("_extract_by_type: unknown doc_type=%s, returning []", doc_type)
        return []


def _extract_beam_details_tiled(upload_id: str, img_path) -> dict:
    """
    Tile the beam-details image and run BEAM_DETAILS_PROMPT on each tile,
    then expand groups in Python.

    Returns {beam_id: {size, low_confidence}} (already normalised form).
    """
    from pathlib import Path
    from concurrent.futures import ThreadPoolExecutor
    import hashlib, json as _json

    from backend.services.dynamic_extraction_prompts import (
        BEAM_DETAILS_PROMPT, BEAM_DETAILS_SCHEMA, expand_beam_detail_groups,
    )
    from backend.services.beam_extractor import _tile_image_multipass
    from google import genai as _genai
    from google.genai import types as _types
    from backend.config import get_settings
    import base64

    settings = get_settings()
    model = getattr(settings, "gemini_beam_model", None) or settings.gemini_vision_model

    # Tile the full-resolution image
    import tempfile, os
    tile_dir = Path(tempfile.mkdtemp(prefix="beam_detail_tiles_"))
    try:
        tiles = _tile_image_multipass(Path(img_path), str(tile_dir))
    except Exception as exc:
        logger.error("Tiling failed for %s: %s", img_path, exc)
        return {}

    logger.info("beam_details extraction: %d tiles from %s", len(tiles), img_path)

    # In-process cache (same key format as beam_extractor._TILE_CACHE)
    _DETAIL_CACHE: dict[str, list[dict]] = {}

    def _call_one_tile(tile_path: str) -> list[dict]:
        img_bytes = Path(tile_path).read_bytes()
        cache_key = hashlib.sha256(img_bytes + model.encode()).hexdigest()
        if cache_key in _DETAIL_CACHE:
            return _DETAIL_CACHE[cache_key]

        img_b64 = base64.b64encode(img_bytes).decode()
        client   = _genai.Client(api_key=settings.gemini_api_key)
        try:
            response = client.models.generate_content(
                model=model,
                contents=[
                    {"role": "user", "parts": [
                        {"text": BEAM_DETAILS_PROMPT},
                        {"inline_data": {"mime_type": "image/png", "data": img_b64}},
                    ]},
                ],
                config=_types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=BEAM_DETAILS_SCHEMA,
                    temperature=0,
                ),
            )
            raw = (response.text or "").strip()
            entries = _json.loads(raw)
        except Exception as exc:
            logger.warning("BEAM_DETAILS tile call failed: %s", exc)
            entries = []

        if not isinstance(entries, list):
            entries = []
        _DETAIL_CACHE[cache_key] = entries
        return entries

    # Run tiles in parallel (max 4 workers to avoid rate limits)
    all_entries: list[dict] = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        futures = {ex.submit(_call_one_tile, t[0] if isinstance(t, tuple) else t): t
                   for t in tiles}
        for fut, tile in futures.items():
            try:
                all_entries.extend(fut.result())
            except Exception as exc:
                logger.warning("Tile extraction failed: %s", exc)

    # Cleanup tile directory
    import shutil
    try:
        shutil.rmtree(str(tile_dir), ignore_errors=True)
    except Exception:
        pass

    logger.info("beam_details: collected %d raw entries from %d tiles", len(all_entries), len(tiles))

    # Python post-processing: expand groups
    result = expand_beam_detail_groups(all_entries)
    logger.info("beam_details: expanded to %d unique beam IDs", len(result))
    return result


def _build_not_parsed_sheet(wb, status_text: str, filename_a: str, filename_b: str) -> None:
    """Build a single red-banner sheet when the guard fires."""
    from openpyxl.utils import get_column_letter
    ws = wb.active
    ws.title = "Comparison Not Performed"

    _RED_FILL = "DC2626"
    col_count = 3

    ws.merge_cells(f"A1:{get_column_letter(col_count)}1")
    cell = ws["A1"]
    cell.value = status_text
    cell.fill  = _make_fill(_RED_FILL)
    cell.font  = _make_font(bold=True, color=_WHITE, size=13)
    cell.alignment = _make_alignment(wrap=False, horizontal="left")
    ws.row_dimensions[1].height = 36

    ws.merge_cells(f"A3:{get_column_letter(col_count)}3")
    ws["A3"].value = (
        "The reference document could not be parsed — no elements were extracted. "
        "A comparison cannot be performed. "
        "Please verify that the correct reference file was uploaded."
    )
    ws["A3"].font = _make_font(size=10, color=_RED_FG)
    ws["A3"].alignment = _make_alignment(wrap=True, horizontal="left")
    ws.row_dimensions[3].height = 48

    ws.cell(row=5, column=1, value="Drawing checked:").font  = _make_font(bold=True, size=9)
    ws.cell(row=5, column=2, value=filename_a).font          = _make_font(size=9)
    ws.cell(row=6, column=1, value="Reference (failed):").font = _make_font(bold=True, size=9)
    ws.cell(row=6, column=2, value=filename_b).font          = _make_font(size=9)

    for col in "ABC":
        ws.column_dimensions[col].width = 35


def _patch_consistent_subtitle(wb, subtitle_text: str) -> None:
    """Update the subtitle on 'D - Consistent' sheet for size_class strategy."""
    try:
        ws = wb["D - Consistent"]
        from openpyxl.utils import get_column_letter
        col_count = 6
        # Row 2 is the subtitle row (written by _build_consistent_sheet)
        for cell in ws[2]:
            cell.value = None
        ws.merge_cells(f"A2:{get_column_letter(col_count)}2")
        ws["A2"].value = subtitle_text
        ws["A2"].font  = _make_font(bold=False, color="475569", size=9)
        ws["A2"].alignment = _make_alignment(wrap=False, horizontal="left")
    except Exception as exc:
        logger.warning("Could not patch D-sheet subtitle: %s", exc)


# ---------------------------------------------------------------------------
# Bar Bending Schedule Excel — beam detail drawings
# ---------------------------------------------------------------------------

# Colour per bar diameter
_DIA_COLORS = {
    8:  ("FFF3E0", "E65100"),   # orange tint
    10: ("E8F5E9", "1B5E20"),   # green tint
    12: ("E3F2FD", "0D47A1"),   # blue tint
    16: ("F3E5F5", "4A148C"),   # purple tint
    20: ("FCE4EC", "880E4F"),   # pink tint
    25: ("FFF8E1", "F57F17"),   # amber tint
    32: ("EFEBE9", "3E2723"),   # brown tint
}
_DEFAULT_DIA_COLOR = ("F5F5F5", "212121")


def _bbs_header(ws, row: int, values: list[str]):
    from openpyxl.styles import Border, Side, PatternFill, Font, Alignment
    fill   = PatternFill(start_color=_HDR_BG, end_color=_HDR_BG, fill_type="solid")
    font   = Font(bold=True, color=_WHITE, size=9)
    align  = Alignment(horizontal="center", vertical="center", wrap_text=False)
    thin   = Side(style="thin", color="CCCCCC")
    border = Border(bottom=thin)
    for ci, val in enumerate(values, start=1):
        c = ws.cell(row=row, column=ci, value=val)
        c.fill = fill; c.font = font; c.alignment = align; c.border = border


def _bbs_data_row(ws, row: int, values: list, dia_mm: int = 0):
    from openpyxl.styles import PatternFill, Font, Alignment
    bg, fg = _DIA_COLORS.get(dia_mm, _DEFAULT_DIA_COLOR)
    fill   = PatternFill(start_color=bg, end_color=bg, fill_type="solid")
    font   = Font(color=fg, size=9)
    align  = Alignment(horizontal="center", vertical="center")
    for ci, val in enumerate(values, start=1):
        c = ws.cell(row=row, column=ci, value=val)
        c.fill = fill; c.font = font; c.alignment = align


def _bbs_sheet(wb, beam_detail: dict, bbs_rows: list[dict], summary: dict, sheet_name: str):
    """Build one Bar Bending Schedule sheet for a single beam."""
    from openpyxl.styles import Font, Alignment, PatternFill
    ws = wb.create_sheet(title=sheet_name[:31])

    bid    = beam_detail.get("beam_id", "?")
    width  = beam_detail.get("width_mm", 0)
    depth  = beam_detail.get("depth_mm", 0)
    span   = beam_detail.get("span_mm", 0)
    cover  = beam_detail.get("cover_mm", 25)

    # ---- Title ----
    ws.merge_cells("A1:G1")
    title_cell = ws["A1"]
    title_cell.value = f"{bid} — Beam Bar Bending Schedule"
    title_cell.font  = Font(bold=True, size=13, color=_WHITE)
    title_cell.fill  = PatternFill(start_color=_NAVY, end_color=_NAVY, fill_type="solid")
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 24

    # ---- Info row ----
    ws.merge_cells("A2:G2")
    info_cell = ws["A2"]
    info_cell.value = (
        f"Section: {width}×{depth}mm  |  Span: {span}mm  |  Cover: {cover}mm"
    )
    info_cell.font      = Font(size=9, color=_NAVY)
    info_cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[2].height = 16

    # ---- Table header ----
    headers = ["Mark", "Bars", "Dia", "Cut Length (mm)", "Total Length (m)", "kg/m", "Weight (kg)"]
    _bbs_header(ws, 4, headers)
    ws.row_dimensions[4].height = 18

    # ---- Data rows ----
    r = 5
    for row in bbs_rows:
        _bbs_data_row(ws, r, [
            row["mark"],
            row["bars"],
            row["dia"],
            f"{row['cut_length_mm']:,}",
            row["total_length_m"],
            row["kgpm"],
            row["weight_kg"],
        ], dia_mm=row["dia_mm"])
        ws.row_dimensions[r].height = 15
        r += 1

    # ---- Subtotal ----
    from openpyxl.styles import Border, Side
    thin = Side(style="medium", color=_NAVY)
    total_kg = summary["total_kg"]
    ws.merge_cells(f"A{r}:F{r}")
    tc = ws.cell(row=r, column=1, value="TOTAL STEEL (net)")
    tc.font      = Font(bold=True, size=9, color=_NAVY)
    tc.alignment = Alignment(horizontal="right", vertical="center")
    tw = ws.cell(row=r, column=7, value=total_kg)
    tw.font      = Font(bold=True, size=10, color=_NAVY)
    tw.alignment = Alignment(horizontal="center", vertical="center")
    r += 1

    # ---- 3% wastage ----
    ws.merge_cells(f"A{r}:F{r}")
    wc = ws.cell(row=r, column=1, value="+ 3% cutting wastage")
    wc.font      = Font(size=9, color="555555")
    wc.alignment = Alignment(horizontal="right", vertical="center")
    ww = ws.cell(row=r, column=7, value=summary["wastage_kg"])
    ww.font      = Font(size=9, color="555555")
    ww.alignment = Alignment(horizontal="center", vertical="center")
    r += 2

    # ---- Summary by diameter ----
    ws.cell(row=r, column=1, value="Summary by diameter:").font = Font(bold=True, size=9, color=_NAVY)
    r += 1
    for dia_str, kg in sorted(summary["by_dia"].items()):
        dia_mm = int(dia_str.replace("T", ""))
        bg, fg = _DIA_COLORS.get(dia_mm, _DEFAULT_DIA_COLOR)
        c1 = ws.cell(row=r, column=1, value=dia_str)
        c1.font = Font(bold=True, size=9, color=fg)
        c1.fill = PatternFill(start_color=bg, end_color=bg, fill_type="solid")
        c2 = ws.cell(row=r, column=2, value=f"{kg} kg")
        c2.font = Font(size=9, color=fg)
        c2.fill = PatternFill(start_color=bg, end_color=bg, fill_type="solid")
        r += 1

    r += 1
    # ---- Sanity check ----
    vol   = summary["vol_m3"]
    dens  = summary["density_kgm3"]
    flag  = "" if 100 <= dens <= 200 else "  ⚠ CHECK"
    sane  = ws.cell(row=r, column=1,
                    value=f"Sanity check: concrete vol = {vol} m³  →  {dens} kg/m³ (target 100–150){flag}")
    sane.font      = Font(size=8, color="555555" if not flag else "CC0000")
    sane.alignment = Alignment(horizontal="left")
    ws.merge_cells(f"A{r}:G{r}")

    # ---- Column widths ----
    for col, w in zip("ABCDEFG", [28, 8, 8, 18, 18, 8, 12]):
        ws.column_dimensions[col].width = w


def generate_bbs_excel(upload_id: str) -> io.BytesIO:
    """
    Generate a Bar Bending Schedule Excel workbook from a beam detail drawing.
    One sheet per beam found, plus a combined Summary sheet.
    """
    from openpyxl import Workbook
    from backend.services.drawing_processor import get_upload_dir
    from backend.services.beam_detail_extractor import (
        extract_beam_details, calculate_bbs, bbs_summary,
    )

    upload_dir = get_upload_dir(upload_id)
    img_path   = upload_dir / "page_1.png"
    if not img_path.exists():
        raise ValueError(f"page_1.png not found for upload {upload_id}")

    beams = extract_beam_details(img_path)
    if not beams:
        raise ValueError("No beam details could be extracted from this drawing")

    wb = Workbook()
    wb.remove(wb.active)   # remove default empty sheet

    all_rows: list[tuple[dict, list[dict], dict]] = []
    for beam in beams:
        rows    = calculate_bbs(beam)
        summary = bbs_summary(beam, rows)
        bid     = beam.get("beam_id", "Beam")
        _bbs_sheet(wb, beam, rows, summary, bid)
        all_rows.append((beam, rows, summary))
        logger.info("[BBS] Built sheet for %s: %d rows, %.1f kg", bid, len(rows), summary["total_kg"])

    # ---- Combined summary sheet (all beams) ----
    if len(all_rows) > 1:
        _bbs_combined_summary(wb, all_rows)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def _bbs_combined_summary(wb, all_rows):
    """Build a Summary sheet listing all beams with their total weight."""
    from openpyxl.styles import Font, Alignment, PatternFill
    ws = wb.create_sheet(title="Summary", index=0)

    ws.merge_cells("A1:E1")
    ws["A1"].value     = "Reinforcement Quantity Summary"
    ws["A1"].font      = Font(bold=True, size=13, color=_WHITE)
    ws["A1"].fill      = PatternFill(start_color=_NAVY, end_color=_NAVY, fill_type="solid")
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 24

    headers = ["Beam", "Section", "Span (mm)", "Net Weight (kg)", "+3% Wastage (kg)"]
    _bbs_header(ws, 3, headers)

    r = 4
    grand_total = 0.0
    for detail, rows, summary in all_rows:
        alt = (r % 2 == 0)
        bg  = _ALT_BG if alt else _WHITE
        from openpyxl.styles import PatternFill as PF, Font as F, Alignment as Al
        fill = PF(start_color=bg, end_color=bg, fill_type="solid")
        vals = [
            detail.get("beam_id", "?"),
            f"{detail.get('width_mm')}×{detail.get('depth_mm')}mm",
            detail.get("span_mm", 0),
            summary["total_kg"],
            summary["wastage_kg"],
        ]
        for ci, v in enumerate(vals, start=1):
            c = ws.cell(row=r, column=ci, value=v)
            c.fill      = fill
            c.font      = F(size=9, color=_NAVY)
            c.alignment = Al(horizontal="center", vertical="center")
        grand_total += summary["total_kg"]
        r += 1

    # grand total row
    ws.merge_cells(f"A{r}:C{r}")
    ws.cell(row=r, column=1, value="GRAND TOTAL").font = Font(bold=True, size=10, color=_NAVY)
    ws.cell(row=r, column=4, value=round(grand_total, 1)).font = Font(bold=True, size=10, color=_NAVY)
    ws.cell(row=r, column=5, value=round(grand_total * 1.03, 1)).font = Font(bold=True, size=10, color=_NAVY)

    for col, w in zip("ABCDE", [14, 18, 14, 18, 18]):
        ws.column_dimensions[col].width = w
