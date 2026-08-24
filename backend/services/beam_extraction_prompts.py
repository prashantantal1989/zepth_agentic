"""
Gemini Vision prompts for the beam extraction pipeline.

Usage notes (critical):
  - ALWAYS call Gemini with temperature=0 and the response_schema below.
  - PASS 1 runs once per tile. PASS 2 runs once per deduped beam (cropped label image).
  - REFERENCE prompt runs on the ETABS PDF image (it has NO beam IDs - only section tags).
  - Never let Gemini do the comparison or write the summary. Python does that.
"""

# ============================================================
# PASS 1 - BEAM LABEL DETECTION (one call per tile)
# ============================================================

PASS1_DETECTION_PROMPT = """You are extracting BEAM labels from one tile of a structural floor plan drawing.

WHAT A BEAM LABEL LOOKS LIKE:
- Pattern: B<number> usually followed by a size in parentheses.
  Examples: "B13 (230x600)", "B111 (200x450)", "B10 (200x400)", "B1 (400~150x600)"
- Labels for VERTICAL beams are ROTATED 90 degrees. Read rotated text carefully.
- Labels often overlap hatch patterns, wall fills, and other annotations.

WHAT IS **NOT** A BEAM - NEVER INCLUDE THESE:
- Column tags: "BC" + number, usually inside an oval, e.g. "BC6 400x920",
  "BC1 230x4510", "BC8 230x3220". Anything starting with BC is a COLUMN.
- Slab marks: S1, S2, S3, S4, S6, S7 and thickness boxes like "125 THK", "300 THK"
- Staircase / misc beams tagged MB or CS (e.g. MB3, CS1)
- Grid bubbles, dimension strings, level markers, section markers (A-A, B-B)

READING RULES:
1. Report ONLY labels you can actually SEE in this tile. Do NOT infer,
   continue, or complete numeric sequences. Missing numbers are normal
   and expected - some beams are on other tiles.
2. Read the size digits character by character. 200 vs 230 are DIFFERENT
   beams. 450 vs 600 are DIFFERENT depths. Report exactly what is printed.
   NEVER normalize, round, or substitute a more common size.
3. If ANY character of the ID or the size is not clearly legible
   (covered by hatching, cut off, blurry), set "legible": false and put
   whatever you can see in "raw_text". Do NOT output a guessed clean value.
4. If a label is partially cut by the tile edge, still report it with
   "cut_by_edge": true.
5. Give the pixel bounding box of the FULL label (ID + size text) in THIS
   tile's coordinate system, origin at top-left.

DIGIT VERIFICATION — apply to EVERY extracted size:
- '2' vs '7': '2' has a horizontal top bar curving right then a flat base.
  '7' has ONLY a top bar and a diagonal stroke down. Verify the top-left.
- '3' vs '8': '3' has an open left side. '8' is fully closed on both sides.
- '0' vs '6': '0' is a closed oval. '6' has an open top curving inward.
- '5' vs '6': '5' has a flat top-left corner. '6' has a curved top.
- Read EVERY digit independently: "230" = '2' then '3' then '0'.
  Double-check: is the middle digit a '3' or a '7'? They look similar in small text.
- Common structural beam widths: 200, 230, 300, 400. If you read "270", re-examine —
  it is almost certainly "230" with a misread '3'→'7'.

OUTPUT: a strict JSON array only. No markdown, no commentary.
[
  {
    "beam_id": "B13",
    "size": "230x600",
    "rotated": false,
    "legible": true,
    "cut_by_edge": false,
    "raw_text": "B13 (230x600)",
    "bbox": {"x": 120, "y": 340, "w": 180, "h": 28}
  }
]
Return [] if no beam labels are visible in this tile."""


# Gemini structured-output schema for Pass 1 (pass as response_schema with
# response_mime_type="application/json")
PASS1_RESPONSE_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "beam_id":     {"type": "string"},
            "size":        {"type": "string"},
            "rotated":     {"type": "boolean"},
            "legible":     {"type": "boolean"},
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
        "required": ["beam_id", "size", "legible", "cut_by_edge", "raw_text", "bbox"],
    },
}


# ============================================================
# PASS 2 - VERIFICATION RE-READ (one call per deduped beam,
# on a cropped + 3x upscaled image of just that label)
# ============================================================

PASS2_VERIFICATION_PROMPT = """This image shows exactly ONE beam label from a structural drawing,
cropped and enlarged. The text may be rotated 90 degrees.

Read the beam ID and the size EXACTLY as printed, character by character.

Pay extreme attention to easily-confused digits:
- width: 200 vs 230 vs 300 vs 400
- depth: 400 vs 450 vs 600 vs 920
- tapered sections look like "400~150x600" - report the full string

CRITICAL DIGIT PAIRS — double-check each one:
- '2' vs '7': Look at the top-left. '2' curves right then has a flat base.
  '7' is just a top bar + diagonal. "270" is almost always "230" misread.
- '3' vs '8': Is the left side open (3) or closed (8)?
- '0' vs '6': Is the top closed (0) or open (6)?
- For each dimension, read digits LEFT TO RIGHT one by one.
  Example: "230" = '2' then '3' then '0'. Verify each independently.

Rules:
- Report ONLY what is printed. Never substitute a more common size.
- If the label starts with "BC" it is a COLUMN, not a beam:
  set {"is_beam": false}.
- If any character is ambiguous or covered, set "confident": false.

OUTPUT strict JSON only:
{"is_beam": true, "beam_id": "B111", "size": "200x450", "confident": true}"""


PASS2_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "is_beam":   {"type": "boolean"},
        "beam_id":   {"type": "string"},
        "size":      {"type": "string"},
        "confident": {"type": "boolean"},
    },
    "required": ["is_beam", "beam_id", "size", "confident"],
}


# ============================================================
# GAP RECOVERY - targeted search for specific missing beam IDs
# on a half-image crop. Gemini is told exactly which IDs to
# look for, which dramatically improves detection in noisy areas.
# ============================================================

GAP_RECOVERY_PROMPT_TEMPLATE = """You are searching for SPECIFIC beam labels in a structural floor plan drawing.

The following beam IDs were expected but NOT found in previous scans:
{missing_ids}

SEARCH CAREFULLY for these specific labels. They ARE present in the drawing but may be:
- Partially obscured by hatching, wall fills, or other annotations
- Rotated 90 degrees (vertical beams)
- In small text near dense annotations
- Near edges or corners of the image

BEAM LABEL FORMAT: B<number> followed by a size in parentheses.
Examples: "B15 (230x600)", "B12 (230x600)", "B19 (200x400)"

For EACH of the missing beams you find, report its ID, size, and pixel bounding box.
Only report beams from the missing list above. Do NOT report beams already found.

READING RULES:
- Read size digits character by character. 200 vs 230 are DIFFERENT.
- Check rotated text carefully — vertical beams have labels rotated 90°.
- If ANY part of the label is unclear, set "legible": false.

OUTPUT strict JSON array only:
[
  {{
    "beam_id": "B15",
    "size": "230x600",
    "rotated": false,
    "legible": true,
    "cut_by_edge": false,
    "raw_text": "B15 (230x600)",
    "bbox": {{"x": 120, "y": 340, "w": 180, "h": 28}}
  }}
]
Return [] if none of the missing beams can be found."""


GAP_RECOVERY_RESPONSE_SCHEMA = PASS1_RESPONSE_SCHEMA  # Same schema as Pass 1


# ============================================================
# REFERENCE (ETABS) EXTRACTION - the reference PDF has NO beam
# numbers. Only section tags. Do not ask for beam IDs.
# ============================================================

REFERENCE_EXTRACTION_PROMPT = """You are extracting beam SECTION TAGS from an ETABS structural model
export. This drawing has NO beam numbers (no B1, B2...). It only has:
- yellow/thin lines = beam center lines
- green text tags on each beam = section tag, format B<width>.<depth>.M<grade>
  Examples: "B23.60.M35" means 230x600 grade M35
            "B20.45.M35" means 200x450 grade M35
            "B20.40.M35" means 200x400 grade M35
            "B30.60.M35" means 300x600 grade M35
- red filled rectangles = shear walls (IGNORE)

For every section tag you can see, output:
1. the tag exactly as printed
2. the decoded size in mm (tag width x10, tag depth x10)
3. the pixel bbox of the tag text
4. the orientation of the beam line it sits on ("horizontal" or "vertical")

Rules:
- Report only tags you can actually see. Do not infer or count.
- If a tag is illegible, set "legible": false with your best raw reading.

OUTPUT strict JSON array only:
[
  {
    "tag": "B23.60.M35",
    "size_mm": "230x600",
    "orientation": "horizontal",
    "legible": true,
    "bbox": {"x": 0, "y": 0, "w": 0, "h": 0}
  }
]"""


REFERENCE_RESPONSE_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "tag":         {"type": "string"},
            "size_mm":     {"type": "string"},
            "orientation": {"type": "string", "enum": ["horizontal", "vertical"]},
            "legible":     {"type": "boolean"},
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
        "required": ["tag", "size_mm", "legible", "bbox"],
    },
}


# ============================================================
# BEAM DETAIL — BAR BENDING SCHEDULE EXTRACTION
# One call on the full-res beam detail drawing image.
# Gemini reads geometry ONLY. Python does all the maths.
# ============================================================

_BEAM_ITEM_SCHEMA = {
    "type": "object",
    "properties": {
        "beam_id":   {"type": "string"},
        "width_mm":  {"type": "integer"},
        "depth_mm":  {"type": "integer"},
        "span_mm":   {"type": "integer"},
        "cover_mm":  {"type": "integer"},
        "through_bars": {
            "type": "object",
            "properties": {
                "top":           {"type": "array", "items": {"type": "object", "properties": {"count": {"type": "integer"}, "dia_mm": {"type": "integer"}, "bar_type": {"type": "string"}}, "required": ["count", "dia_mm"]}},
                "bottom_main":   {"type": "array", "items": {"type": "object", "properties": {"count": {"type": "integer"}, "dia_mm": {"type": "integer"}, "bar_type": {"type": "string"}}, "required": ["count", "dia_mm"]}},
                "bottom_second": {"type": "array", "items": {"type": "object", "properties": {"count": {"type": "integer"}, "dia_mm": {"type": "integer"}, "bar_type": {"type": "string"}}, "required": ["count", "dia_mm"]}},
                "face":          {"type": "array", "items": {"type": "object", "properties": {"count": {"type": "integer"}, "dia_mm": {"type": "integer"}, "bar_type": {"type": "string"}}, "required": ["count", "dia_mm"]}},
            },
        },
        "extra_top_bars": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "side":    {"type": "string"},
                    "zone_mm": {"type": "integer"},
                    "lap_mm":  {"type": "integer"},
                    "bars":    {"type": "array", "items": {"type": "object", "properties": {"count": {"type": "integer"}, "dia_mm": {"type": "integer"}, "bar_type": {"type": "string"}}, "required": ["count", "dia_mm"]}},
                },
                "required": ["side", "zone_mm", "bars"],
            },
        },
        "extra_bottom_bars": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "side":    {"type": "string"},
                    "zone_mm": {"type": "integer"},
                    "lap_mm":  {"type": "integer"},
                    "bars":    {"type": "array", "items": {"type": "object", "properties": {"count": {"type": "integer"}, "dia_mm": {"type": "integer"}, "bar_type": {"type": "string"}}, "required": ["count", "dia_mm"]}},
                },
                "required": ["side", "zone_mm", "bars"],
            },
        },
        "middle_top_bars": {
            "type": "array",
            "items": {"type": "object", "properties": {"count": {"type": "integer"}, "dia_mm": {"type": "integer"}, "bar_type": {"type": "string"}, "lap_mm": {"type": "integer"}}, "required": ["count", "dia_mm"]},
        },
        "stirrup_zones": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "length_mm":  {"type": "integer"},
                    "dia_mm":     {"type": "integer"},
                    "spacing_mm": {"type": "integer"},
                    "legs":       {"type": "integer"},
                },
                "required": ["length_mm", "dia_mm", "spacing_mm"],
            },
        },
    },
    "required": ["beam_id", "width_mm", "depth_mm", "span_mm", "cover_mm", "through_bars", "stirrup_zones"],
}

BEAM_DETAIL_PROMPT = """You are reading a structural drawing that may show ONE or MORE beam detail elevations and sections.

For EACH beam shown, extract the reinforcement data EXACTLY as printed. Do NOT calculate lengths or weights.

WHAT TO READ PER BEAM:
1. Beam label (e.g. "B18"), width × depth from label or cross-section
2. Total span in mm (the main horizontal dimension on the elevation)
3. Concrete cover in mm (shown on section as "25 ALL AROUND" or similar — default 25 if not stated)
4. Through bars — bars running the full span:
   - top face bars (e.g. "2-20T" → count=2, dia=20)
   - bottom main bars
   - bottom second layer (if a second row of bottom bars is shown)
   - face/side bars (if any bars are shown on the side face of the deep beam)
5. Extra top bars — shorter bars over supports only:
   - side: "left" or "right"
   - zone_mm: the horizontal dimension of that extra bar zone
   - lap_mm: the overlap length shown (or 500 if not stated)
   - bars: list of {count, dia_mm}
6. Extra bottom bars — shorter bars near bottom of supports (if any):
   - same format as extra_top_bars
7. Middle top bars — short bars at midspan top (if any):
   - count, dia_mm, lap_mm
8. Stirrup zones — left to right:
   - length_mm, dia_mm, spacing_mm, legs (default 2 if not stated)

RULES:
- Report every beam you can see. Do NOT skip beams.
- Report only what is clearly printed. Set unknown values to 0.
- Zone lengths come from dimension numbers on the elevation (e.g. 1100, 500).
- Stirrup zone lengths may be stated separately from bar zones.
- "T" = high-yield deformed bar, "R" = plain round bar — read the suffix on each bar notation.

OUTPUT strict JSON array only — one object per beam, no markdown:
[
  {
    "beam_id": "B18",
    "width_mm": 230,
    "depth_mm": 600,
    "span_mm": 4290,
    "cover_mm": 25,
    "through_bars": {
      "top": [{"count": 2, "dia_mm": 20, "bar_type": "T"}],
      "bottom_main": [{"count": 2, "dia_mm": 16, "bar_type": "T"}],
      "bottom_second": [{"count": 2, "dia_mm": 10, "bar_type": "T"}],
      "face": []
    },
    "extra_top_bars": [
      {"side": "left",  "zone_mm": 1100, "lap_mm": 500, "bars": [{"count": 2, "dia_mm": 16, "bar_type": "T"}]},
      {"side": "right", "zone_mm": 1100, "lap_mm": 500, "bars": [{"count": 2, "dia_mm": 20, "bar_type": "T"}, {"count": 1, "dia_mm": 12, "bar_type": "T"}]}
    ],
    "extra_bottom_bars": [],
    "middle_top_bars": [{"count": 2, "dia_mm": 10, "bar_type": "T", "lap_mm": 500}],
    "stirrup_zones": [
      {"length_mm": 1575, "dia_mm": 8, "spacing_mm": 175, "legs": 2},
      {"length_mm": 1140, "dia_mm": 8, "spacing_mm": 200, "legs": 2},
      {"length_mm": 1575, "dia_mm": 8, "spacing_mm": 175, "legs": 2}
    ]
  }
]
Return [] if no beam details are visible."""

BEAM_DETAIL_SCHEMA = {
    "type": "array",
    "items": _BEAM_ITEM_SCHEMA,
}
