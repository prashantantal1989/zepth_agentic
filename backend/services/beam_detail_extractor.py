"""
Beam detail drawing extractor — Bar Bending Schedule (BBS) generator.

Handles multiple beam types on one drawing dynamically.
Gemini reads the visual geometry; Python does all arithmetic.

Public API:
    extract_beam_details(img_path)       -> list[dict]  (one dict per beam on the page)
    calculate_bbs(beam_detail)           -> list[dict]  (BBS rows for one beam)
    bbs_summary(beam_detail, bbs_rows)   -> dict        (totals, wastage, sanity check)
"""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Unit weights kg/m — (dia² / 162.2) formula, pre-computed for common sizes
# ---------------------------------------------------------------------------
UNIT_WEIGHT: dict[int, float] = {
    6:  0.222,
    8:  0.395,
    10: 0.617,
    12: 0.888,
    16: 1.578,
    20: 2.469,
    25: 3.854,
    32: 6.313,
    40: 9.865,
}


def _uw(dia_mm: int) -> float:
    return UNIT_WEIGHT.get(dia_mm, round((dia_mm ** 2) / 162.2, 3))


# ---------------------------------------------------------------------------
# Cut length helpers — all deterministic Python, never Gemini
# ---------------------------------------------------------------------------

def _through_top_length(span_mm: int, leg: int = 250, embedment: int = 150) -> int:
    """Top through bars bent 90° into supports: span + 2×(leg + embedment)."""
    return span_mm + 2 * (leg + embedment)


def _through_bottom_main_length(span_mm: int, leg: int = 250, embedment: int = 125) -> int:
    """Bottom main bars bent up: span + 2×(leg + embedment)."""
    return span_mm + 2 * (leg + embedment)


def _through_bottom_second_length(span_mm: int, cover_mm: int) -> int:
    """Bottom second-layer bars — shorter, stopping before supports."""
    return max(span_mm - 2 * (cover_mm + 150), 0)


def _face_bar_length(span_mm: int, cover_mm: int, lap: int = 500) -> int:
    """Side face bars — typically full span minus a small setback."""
    return max(span_mm - 2 * cover_mm + lap, 0)


def _extra_bar_length(zone_mm: int, lap_mm: int, tolerance: int = 150) -> int:
    """Support-zone extra bars: zone + lap + cutting tolerance."""
    return zone_mm + lap_mm + tolerance


def _middle_bar_length(midspan_mm: int, lap_mm: int, tolerance: int = 90) -> int:
    """Midspan top bars lapping into support bars each side."""
    return midspan_mm + 2 * lap_mm + tolerance


def _stirrup_length(width_mm: int, depth_mm: int, cover_mm: int,
                    legs: int = 2, hook_allowance: int = 190) -> int:
    """
    Closed stirrup cut length for N-legged link:
      2-leg:  2×(b−2c) + 2×(h−2c) + hook
      4-leg:  add one internal cross-tie across the width
    """
    perimeter = 2 * (width_mm - 2 * cover_mm) + 2 * (depth_mm - 2 * cover_mm)
    if legs == 4:
        perimeter += (width_mm - 2 * cover_mm)  # one extra cross-leg
    return perimeter + hook_allowance


def _stirrup_count(zones: list[dict]) -> int:
    """
    Count stirrups across all zones.
    First position of zone 0 counts as +1 (the very first stirrup).
    Shared zone boundaries are not double-counted.
    E.g. B18: left(1575@175)=10, mid(1140@200)=5, right(1575@175)=10 → 25
    """
    if not zones:
        return 0
    total = 0
    for i, z in enumerate(zones):
        length  = z.get("length_mm", 0)
        spacing = max(z.get("spacing_mm", 1), 1)
        count   = math.floor(length / spacing)
        if i == 0:
            count += 1   # include position 0
        total += count
    return total


# ---------------------------------------------------------------------------
# Gemini extraction
# ---------------------------------------------------------------------------

def _get_gemini_client():
    from google import genai as _genai
    from backend.config import get_settings
    settings = get_settings()
    return _genai.Client(api_key=settings.gemini_api_key), settings.gemini_vision_model


def extract_beam_details(img_path: Path) -> list[dict]:
    """
    Send the beam detail drawing image to Gemini.
    Returns list of beam detail dicts — one per beam found on the page.
    Returns [] on failure.
    """
    from google.genai import types as _types
    from backend.services.beam_extraction_prompts import BEAM_DETAIL_PROMPT, BEAM_DETAIL_SCHEMA

    img_path = Path(img_path)
    client, model = _get_gemini_client()
    try:
        with open(str(img_path), "rb") as f:
            img_bytes = f.read()
        img_part = _types.Part.from_bytes(data=img_bytes, mime_type="image/png")
        response = client.models.generate_content(
            model=model,
            contents=[img_part, BEAM_DETAIL_PROMPT],
            config=_types.GenerateContentConfig(
                temperature=0,
                response_mime_type="application/json",
                response_schema=BEAM_DETAIL_SCHEMA,
            ),
        )
        raw = (response.text or "").strip()
        beams = json.loads(raw) if raw else []
        if not isinstance(beams, list):
            beams = []
        logger.info("[BBS] Extracted %d beam(s) from %s", len(beams), img_path.name)
        for b in beams:
            logger.info("[BBS]   %s: %s×%smm span=%smm",
                        b.get("beam_id"), b.get("width_mm"), b.get("depth_mm"), b.get("span_mm"))
        return beams
    except Exception as e:
        logger.error("[BBS] Gemini extraction failed for %s: %s", img_path, e)
        return []


# ---------------------------------------------------------------------------
# BBS calculation (works for any beam type)
# ---------------------------------------------------------------------------

def calculate_bbs(detail: dict) -> list[dict]:
    """
    Given one beam detail dict from Gemini, calculate the full bar bending schedule.
    All arithmetic is Python — Gemini only provides the geometry.

    Returns list of row dicts (one per bar mark):
      mark, bars, dia, cut_length_mm, total_length_m, kgpm, weight_kg
    """
    span    = detail.get("span_mm", 0)
    width   = detail.get("width_mm", 0)
    depth   = detail.get("depth_mm", 0)
    cover   = detail.get("cover_mm", 25)
    through = detail.get("through_bars", {})
    extras_top    = detail.get("extra_top_bars", [])
    extras_bot    = detail.get("extra_bottom_bars", [])
    middles = detail.get("middle_top_bars", [])
    stirrups = detail.get("stirrup_zones", [])

    rows: list[dict] = []

    # ---- Top through bars ----
    for b in through.get("top", []):
        cut = _through_top_length(span)
        rows.append(_row("Top through", b.get("count", 0), b.get("dia_mm", 0), cut))

    # ---- Extra top bars (both supports) ----
    for extra in extras_top:
        side = extra.get("side", "")
        zone = extra.get("zone_mm", 0)
        lap  = extra.get("lap_mm", 500)
        cut  = _extra_bar_length(zone, lap)
        for b in extra.get("bars", []):
            rows.append(_row(f"Top extra – {side}", b.get("count", 0), b.get("dia_mm", 0), cut))

    # ---- Middle top bars ----
    # Midspan = span minus the two extra zones
    left_zone  = next((e.get("zone_mm", 0) for e in extras_top if e.get("side") == "left"),  0)
    right_zone = next((e.get("zone_mm", 0) for e in extras_top if e.get("side") == "right"), 0)
    midspan = max(span - left_zone - right_zone, 0)
    for b in middles:
        lap = b.get("lap_mm", 500)
        cut = _middle_bar_length(midspan, lap)
        rows.append(_row("Top middle", b.get("count", 0), b.get("dia_mm", 0), cut))

    # ---- Bottom main bars ----
    for b in through.get("bottom_main", []):
        cut = _through_bottom_main_length(span)
        rows.append(_row("Bottom main", b.get("count", 0), b.get("dia_mm", 0), cut))

    # ---- Bottom second layer ----
    for b in through.get("bottom_second", []):
        cut = _through_bottom_second_length(span, cover)
        rows.append(_row("Bottom 2nd layer", b.get("count", 0), b.get("dia_mm", 0), cut))

    # ---- Face / side bars ----
    for b in through.get("face", []):
        cut = _face_bar_length(span, cover)
        rows.append(_row("Face bars", b.get("count", 0), b.get("dia_mm", 0), cut))

    # ---- Extra bottom bars (e.g. cantilever or varying section) ----
    for extra in extras_bot:
        side = extra.get("side", "")
        zone = extra.get("zone_mm", 0)
        lap  = extra.get("lap_mm", 500)
        cut  = _extra_bar_length(zone, lap)
        for b in extra.get("bars", []):
            rows.append(_row(f"Bottom extra – {side}", b.get("count", 0), b.get("dia_mm", 0), cut))

    # ---- Stirrups ----
    if stirrups:
        # Group by dia+spacing in case different stirrup types are used
        stir_groups: dict[tuple, list[dict]] = {}
        for z in stirrups:
            key = (z.get("dia_mm", 8), z.get("spacing_mm", 175), z.get("legs", 2))
            stir_groups.setdefault(key, []).append(z)

        if len(stir_groups) == 1:
            # All same stirrups — single count row
            dia, spacing, legs = list(stir_groups.keys())[0]
            count = _stirrup_count(stirrups)
            cut   = _stirrup_length(width, depth, cover, legs)
            rows.append(_row("Stirrups", count, dia, cut))
        else:
            # Mixed stirrups — one row per group
            for (dia, spacing, legs), zones in stir_groups.items():
                count = _stirrup_count(zones)
                cut   = _stirrup_length(width, depth, cover, legs)
                label = f"Stirrups T{dia}@{spacing}"
                rows.append(_row(label, count, dia, cut))

    return [r for r in rows if r["bars"] > 0 and r["dia_mm"] > 0]


def _row(mark: str, count: int, dia_mm: int, cut_length_mm: int) -> dict:
    uw       = _uw(dia_mm)
    total_m  = round(count * cut_length_mm / 1000, 2)
    weight   = round(total_m * uw, 1)
    return {
        "mark":           mark,
        "bars":           count,
        "dia":            f"T{dia_mm}",
        "dia_mm":         dia_mm,
        "cut_length_mm":  cut_length_mm,
        "total_length_m": total_m,
        "kgpm":           uw,
        "weight_kg":      weight,
    }


def bbs_summary(detail: dict, rows: list[dict]) -> dict:
    """
    Totals by diameter, overall weight, 3% wastage, and sanity check density.
    """
    by_dia: dict[str, float] = {}
    for row in rows:
        key = row["dia"]
        by_dia[key] = round(by_dia.get(key, 0.0) + row["weight_kg"], 1)

    total_kg   = round(sum(r["weight_kg"] for r in rows), 1)
    wastage_kg = round(total_kg * 1.03, 1)

    span   = detail.get("span_mm", 0) / 1000
    b      = detail.get("width_mm", 0) / 1000
    h      = detail.get("depth_mm", 0) / 1000
    vol_m3 = round(b * h * span, 3)
    density = round(total_kg / vol_m3, 0) if vol_m3 > 0 else 0

    return {
        "by_dia":       by_dia,
        "total_kg":     total_kg,
        "wastage_kg":   wastage_kg,
        "vol_m3":       vol_m3,
        "density_kgm3": density,
    }
