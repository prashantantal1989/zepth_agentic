"""
Multi-pass beam extraction engine.

Pass 1: One Gemini call per image tile — detects beam labels with pixel bboxes.
Pass 2: One Gemini call per ambiguous beam — verifies on 3x upscaled crop.
Reference: One Gemini call on ETABS image — extracts section tags.
Python: All deduplication, comparison math, gap checking, and summary counts.

Public API:
    extract_beams_from_page(img_path)         -> list[dict]
    extract_reference_sections(img_path)      -> list[dict]
    compare_and_build_report(drawing_beams, ref_sections, filename_a, filename_b) -> dict
"""

from __future__ import annotations

import hashlib
import json
import logging
import random
import re
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Per-tile result cache (in-process, keyed by SHA-256 of tile bytes + model)
# Survives across multiple generate_comparison_excel calls in the same process.
# Avoids re-rolling the dice when the same tile image is sent twice (retries,
# re-runs, or repeated export clicks).
# ---------------------------------------------------------------------------
_TILE_CACHE: dict[str, list[dict]] = {}

# File-level extraction result cache: keyed by SHA-256(image_bytes).
# Zero model calls when the same image is processed twice (re-exports, retries).
_FILE_RESULT_CACHE: dict[str, list[dict]] = {}

def _tile_cache_key(tile_bytes: bytes, model: str) -> str:
    h = hashlib.sha256(tile_bytes + model.encode()).hexdigest()
    return h

def _cache_get(key: str) -> Optional[list[dict]]:
    return _TILE_CACHE.get(key)

def _cache_set(key: str, result: list[dict]) -> None:
    _TILE_CACHE[key] = result


# ---------------------------------------------------------------------------
# Gemini client helper
# ---------------------------------------------------------------------------

def _get_gemini_client():
    """
    Return (client, model_name).
    Model priority:
      1. GEMINI_BEAM_MODEL env/settings override  (pin a dated model here when stable)
      2. gemini_vision_model from settings         (whatever is configured and known to work)
    The model name is always logged at extraction start so regressions from silent
    model rotations are visible in the log.
    """
    from google import genai as _genai
    from backend.config import get_settings
    settings = get_settings()
    model = getattr(settings, "gemini_beam_model", None) or settings.gemini_vision_model
    return _genai.Client(api_key=settings.gemini_api_key), model


# ---------------------------------------------------------------------------
# Image tiling (returns offsets so bbox can be mapped to page coords)
# ---------------------------------------------------------------------------

def _tile_image_multipass(img_path: Path, tmp_dir: str) -> tuple[list[tuple[str, int, int]], dict]:
    """
    Tile a large image for Pass 1.
    Returns (tiles, meta) where:
      tiles = list of (tile_path, x_offset_px, y_offset_px)
      meta  = {"W": int, "H": int, "tile_rows": int, "tile_cols": int}
    """
    from PIL import Image as _PIL
    img = _PIL.open(str(img_path))
    W, H = img.size

    if W <= 1400 and H <= 1400:
        return [(str(img_path), 0, 0)], {"W": W, "H": H, "tile_rows": 1, "tile_cols": 1}

    tile_rows = 4 if H > W * 2.5 else 4   # 4 rows for all drawings
    tile_cols = 6 if W > H * 1.2 else 4   # 6 cols for landscape (B-207 = 4961×3508 → 24 tiles)
    overlap = 0.15
    step_w, step_h = W / tile_cols, H / tile_rows
    pad_w, pad_h = int(step_w * overlap), int(step_h * overlap)

    tiles = []
    for r in range(tile_rows):
        for c in range(tile_cols):
            x0 = max(0, int(c * step_w) - pad_w)
            y0 = max(0, int(r * step_h) - pad_h)
            x1 = min(W, int((c + 1) * step_w) + pad_w)
            y1 = min(H, int((r + 1) * step_h) + pad_h)
            tile = img.crop((x0, y0, x1, y1))
            tile_path = Path(tmp_dir) / f"tile_r{r}c{c}.png"
            tile.save(str(tile_path))
            tiles.append((str(tile_path), x0, y0))

    logger.info("[TILE] %s (%dx%d) → %d tiles (%dx%d)", img_path.name, W, H, len(tiles), tile_rows, tile_cols)
    return tiles, {"W": W, "H": H, "tile_rows": tile_rows, "tile_cols": tile_cols}


# ---------------------------------------------------------------------------
# Crop + upscale for Pass 2
# ---------------------------------------------------------------------------

def _crop_and_upscale(img_path: Path, bbox: dict, tmp_dir: str, pad: float = 0.2, scale: int = 3) -> Optional[str]:
    """
    Crop the bbox from the full-res page image, pad by `pad` fraction, upscale `scale`x.
    Returns path to cropped PNG, or None on error.
    """
    from PIL import Image as _PIL
    try:
        img = _PIL.open(str(img_path))
        W, H = img.size
        x, y, w, h = bbox["x"], bbox["y"], bbox["w"], bbox["h"]
        pad_px_x = int(w * pad)
        pad_px_y = int(h * pad)
        x0 = max(0, x - pad_px_x)
        y0 = max(0, y - pad_px_y)
        x1 = min(W, x + w + pad_px_x)
        y1 = min(H, y + h + pad_px_y)
        crop = img.crop((x0, y0, x1, y1))
        new_w = max(crop.width * scale, 64)
        new_h = max(crop.height * scale, 64)
        crop = crop.resize((new_w, new_h), _PIL.LANCZOS)
        out = Path(tmp_dir) / f"crop_{x}_{y}.png"
        crop.save(str(out))
        return str(out)
    except Exception as e:
        logger.warning("Crop/upscale failed for bbox %s: %s", bbox, e)
        return None


# ---------------------------------------------------------------------------
# IoU for deduplication
# ---------------------------------------------------------------------------

def _iou(a: dict, b: dict) -> float:
    """Intersection over Union for two {x, y, w, h} bboxes."""
    ax1, ay1 = a["x"], a["y"]
    ax2, ay2 = ax1 + a["w"], ay1 + a["h"]
    bx1, by1 = b["x"], b["y"]
    bx2, by2 = bx1 + b["w"], by1 + b["h"]
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    if inter == 0:
        return 0.0
    union = (ax2 - ax1) * (ay2 - ay1) + (bx2 - bx1) * (by2 - by1) - inter
    return inter / union if union > 0 else 0.0


# ---------------------------------------------------------------------------
# Size parsing
# ---------------------------------------------------------------------------

def _parse_size(size_str: str) -> Optional[tuple[int, int]]:
    """
    Parse a size string like "230x600" or "400~150x600" (tapered).
    Returns (width_mm, depth_mm) for the dominant dimension, or None.
    """
    if not size_str:
        return None
    s = size_str.strip().lower().replace("×", "x").replace("~", "-")
    # Try "WxD" (exact)
    m = re.match(r"^(\d+)[x×](\d+)$", s)
    if m:
        return int(m.group(1)), int(m.group(2))
    # Try tapered "W1-W2xD" → use W1 as dominant width
    m = re.match(r"^(\d+)-\d+[x×](\d+)$", s)
    if m:
        return int(m.group(1)), int(m.group(2))
    return None


def _is_tapered(size_str: str) -> bool:
    """Return True if size string indicates a tapered beam (e.g. "400~150x600", "400-150x600")."""
    if not size_str:
        return False
    return bool(re.search(r"\d+[~\-]\d+[x×]\d+", size_str.strip().lower()))


def _decode_etabs_tag(tag: str) -> Optional[tuple[int, int]]:
    """
    Decode ETABS section tag to (width_mm, depth_mm).
    Handles both "B23.60.M35" and "B23,60,M35" formats.
    Formula: first_number × 10 = width mm, second_number × 10 = depth mm.
    """
    if not tag:
        return None
    # Normalise separators: dots and commas both work
    s = tag.strip().upper()
    # Match B{w}.{d}.M{grade} or B{w},{d},{grade}
    m = re.match(r"^B(\d+)[.,](\d+)[.,]", s)
    if m:
        w = int(m.group(1)) * 10
        d = int(m.group(2)) * 10
        return w, d
    return None


# ---------------------------------------------------------------------------
# Gemini Pass 1 call
# ---------------------------------------------------------------------------

def _retry_after_seconds(exc: Exception) -> Optional[float]:
    """Extract the Retry-After value (seconds) from a Google API 429 exception, if present."""
    # google-genai wraps HTTP errors; the raw response may be on exc.response or exc.args
    try:
        import re as _re
        msg = str(exc)
        # "retry_delay { seconds: 30 }" or "Retry-After: 30"
        m = _re.search(r'retry[_\-]delay[^0-9]*(\d+)', msg, _re.I) or \
            _re.search(r'retry.after[^0-9]*(\d+)', msg, _re.I)
        if m:
            return float(m.group(1))
    except Exception:
        pass
    return None


def _call_pass1(tile_path: str, max_retries: int = 3) -> list[dict]:
    """
    Run PASS1_DETECTION_PROMPT on one tile image. Returns list of raw beam dicts.

    Optimisations:
    - Cache: keyed by SHA-256(tile_bytes + model). Hit → return instantly, no API call.
    - Retry: up to max_retries on 429/503/500 with jittered exponential backoff.
    - Retry-After: honours the header Google sends on 429s.
    - Jitter: ±1s random offset so parallel workers don't retry in lockstep.
    """
    from google.genai import types as _types
    from backend.services.beam_extraction_prompts import PASS1_DETECTION_PROMPT, PASS1_RESPONSE_SCHEMA

    client, model = _get_gemini_client()

    with open(tile_path, "rb") as f:
        img_bytes = f.read()

    # ---- Cache check ----
    cache_key = _tile_cache_key(img_bytes, model)
    cached = _cache_get(cache_key)
    if cached is not None:
        logger.info("[PASS1] %s → %d labels (cache hit)", Path(tile_path).name, len(cached))
        return cached

    img_part = _types.Part.from_bytes(data=img_bytes, mime_type="image/png")

    for attempt in range(1, max_retries + 1):
        try:
            response = client.models.generate_content(
                model=model,
                contents=[img_part, PASS1_DETECTION_PROMPT],
                config=_types.GenerateContentConfig(
                    temperature=0,
                    response_mime_type="application/json",
                    response_schema=PASS1_RESPONSE_SCHEMA,
                ),
            )
            raw = (response.text or "").strip()
            result = json.loads(raw) if raw else []
            if not isinstance(result, list):
                result = []
            logger.info("[PASS1] %s → %d labels (model=%s)", Path(tile_path).name, len(result), model)
            _cache_set(cache_key, result)
            return result

        except Exception as e:
            err_str = str(e).lower()
            is_retryable = any(
                code in err_str
                for code in ("429", "503", "500", "rate", "quota", "unavailable", "deadline")
            )
            if is_retryable and attempt < max_retries:
                # Honour Retry-After if Google sent one; otherwise exponential + jitter
                retry_after = _retry_after_seconds(e)
                base_wait = retry_after if retry_after else (2 ** attempt)
                jitter = random.uniform(0, 1)
                wait = base_wait + jitter
                logger.warning(
                    "[PASS1] %s attempt %d/%d failed (%s) — waiting %.1fs (retry-after=%s)",
                    Path(tile_path).name, attempt, max_retries, e, wait, retry_after,
                )
                time.sleep(wait)
            else:
                logger.error("[PASS1] %s failed after %d attempts: %s", tile_path, attempt, e)
                return []

    return []


# ---------------------------------------------------------------------------
# Gemini Pass 2 call
# ---------------------------------------------------------------------------

def _call_pass2(crop_path: str, max_retries: int = 3) -> Optional[dict]:
    """Run PASS2_VERIFICATION_PROMPT on a cropped beam label image. Retries on rate-limit errors."""
    from google.genai import types as _types
    from backend.services.beam_extraction_prompts import PASS2_VERIFICATION_PROMPT, PASS2_RESPONSE_SCHEMA

    client, model = _get_gemini_client()
    with open(crop_path, "rb") as f:
        img_bytes = f.read()
    img_part = _types.Part.from_bytes(data=img_bytes, mime_type="image/png")

    for attempt in range(1, max_retries + 1):
        try:
            response = client.models.generate_content(
                model=model,
                contents=[img_part, PASS2_VERIFICATION_PROMPT],
                config=_types.GenerateContentConfig(
                    temperature=0,
                    response_mime_type="application/json",
                    response_schema=PASS2_RESPONSE_SCHEMA,
                ),
            )
            raw = (response.text or "").strip()
            return json.loads(raw) if raw else None
        except Exception as e:
            err_str = str(e).lower()
            is_retryable = any(
                code in err_str
                for code in ("429", "503", "500", "rate", "quota", "unavailable", "deadline")
            )
            if is_retryable and attempt < max_retries:
                retry_after = _retry_after_seconds(e)
                wait = (retry_after if retry_after else (2 ** attempt)) + random.uniform(0, 1)
                logger.warning(
                    "[PASS2] %s attempt %d/%d failed — waiting %.1fs",
                    Path(crop_path).name, attempt, max_retries, wait,
                )
                time.sleep(wait)
            else:
                logger.error("[PASS2] Failed for %s: %s", crop_path, e)
                return None
    return None


# ---------------------------------------------------------------------------
# Gemini Reference call
# ---------------------------------------------------------------------------

def _call_reference(img_path: Path) -> list[dict]:
    """Run REFERENCE_EXTRACTION_PROMPT on the ETABS image. Returns list of section tag dicts."""
    from google.genai import types as _types
    from backend.services.beam_extraction_prompts import REFERENCE_EXTRACTION_PROMPT, REFERENCE_RESPONSE_SCHEMA

    client, model = _get_gemini_client()
    try:
        with open(str(img_path), "rb") as f:
            img_bytes = f.read()
        img_part = _types.Part.from_bytes(data=img_bytes, mime_type="image/png")
        response = client.models.generate_content(
            model=model,
            contents=[img_part, REFERENCE_EXTRACTION_PROMPT],
            config=_types.GenerateContentConfig(
                temperature=0,
                response_mime_type="application/json",
                response_schema=REFERENCE_RESPONSE_SCHEMA,
            ),
        )
        raw = (response.text or "").strip()
        result = json.loads(raw) if raw else []
        if not isinstance(result, list):
            result = []
        logger.info("[REFERENCE] %s → %d section tags", img_path.name, len(result))
        return result
    except Exception as e:
        logger.error("[REFERENCE] Failed for %s: %s", img_path, e)
        return []


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def _process_tile(args: tuple) -> list[dict]:
    """
    Worker: run Pass1 on one tile, map bboxes to page coords.

    Plausibility check: if the tile returned 0 beams AND it is not an edge/corner
    tile (where blank margin is expected), log a warning — a plan tile with no
    detections is far more likely a failed API call than a genuinely empty region.
    The warning lets you spot silent failures in the log without crashing.
    """
    tile_path, x_off, y_off, tile_idx = args
    tile_beams = _call_pass1(tile_path)

    results = []
    for b in tile_beams:
        if not b.get("beam_id"):
            continue
        bid = b["beam_id"].strip().upper()
        if bid.startswith(("BC", "S", "CS")):
            continue
        bbox_tile = b.get("bbox") or {}
        page_bbox = {
            "x": bbox_tile.get("x", 0) + x_off,
            "y": bbox_tile.get("y", 0) + y_off,
            "w": bbox_tile.get("w", 0),
            "h": bbox_tile.get("h", 0),
        }
        results.append({
            "id": bid,
            "size": b.get("size", ""),
            "legible": b.get("legible", True),
            "cut_by_edge": b.get("cut_by_edge", False),
            "raw_text": b.get("raw_text", ""),
            "page_bbox": page_bbox,
            "pass_num": 1,
            "tile_idx": tile_idx,
        })

    if len(results) == 0:
        logger.warning(
            "[PASS1] Plausibility: %s returned 0 beams (offset x=%d y=%d) — "
            "possible API failure or genuinely empty tile",
            Path(tile_path).name, x_off, y_off,
        )
    elif len(results) < 5 and x_off > 0 and y_off > 0:
        # BUG 5: interior tiles with very few detections are suspicious on a
        # dense layout plan — log for review (possible extraction gap region).
        logger.warning(
            "[PASS1] LOW DENSITY: %s returned only %d beams (offset x=%d y=%d) — "
            "possible extraction gap; consider re-running at higher DPI",
            Path(tile_path).name, len(results), x_off, y_off,
        )

    return results


def _call_gap_recovery(img_path: str, missing_ids: list[str], max_retries: int = 3) -> list[dict]:
    """
    Run GAP_RECOVERY_PROMPT on an image crop, asking Gemini to find specific missing beam IDs.
    This targeted approach works much better than generic detection for beams in noisy areas.
    """
    from google.genai import types as _types
    from backend.services.beam_extraction_prompts import GAP_RECOVERY_PROMPT_TEMPLATE, GAP_RECOVERY_RESPONSE_SCHEMA

    client, model = _get_gemini_client()
    with open(img_path, "rb") as f:
        img_bytes = f.read()
    img_part = _types.Part.from_bytes(data=img_bytes, mime_type="image/png")

    prompt = GAP_RECOVERY_PROMPT_TEMPLATE.format(missing_ids=", ".join(missing_ids))

    for attempt in range(1, max_retries + 1):
        try:
            response = client.models.generate_content(
                model=model,
                contents=[img_part, prompt],
                config=_types.GenerateContentConfig(
                    temperature=0,
                    response_mime_type="application/json",
                    response_schema=GAP_RECOVERY_RESPONSE_SCHEMA,
                ),
            )
            raw = (response.text or "").strip()
            result = json.loads(raw) if raw else []
            if not isinstance(result, list):
                result = []
            logger.info("[GAP RECOVERY] %s → found %d of missing %s", Path(img_path).name, len(result), missing_ids)
            return result
        except Exception as e:
            err_str = str(e).lower()
            is_retryable = any(code in err_str for code in ("429", "503", "500", "rate", "quota", "unavailable"))
            if is_retryable and attempt < max_retries:
                wait = (2 ** attempt) + random.uniform(0, 1)
                logger.warning("[GAP RECOVERY] attempt %d/%d failed — waiting %.1fs", attempt, max_retries, wait)
                time.sleep(wait)
            else:
                logger.error("[GAP RECOVERY] Failed: %s", e)
                return []
    return []


def _gap_recovery_pass(img_path: Path, missing_ids: list[str], tmp_dir: str, tile_meta: dict) -> list[dict]:
    """
    Targeted recovery pass: split image into 6 vertical strips and ask Gemini
    to find specific missing beam IDs in each strip. Using strips preserves
    text resolution while covering the full drawing.
    """
    from PIL import Image as _PIL_gap
    W, H = tile_meta["W"], tile_meta["H"]

    # Split into 6 vertical strips (each ~1/5 width with overlap)
    # This gives good resolution for text while covering the whole image
    num_strips = 6
    strip_w = W // (num_strips - 1)  # overlapping strips
    full_img = _PIL_gap.open(str(img_path))

    strip_args = []
    for i in range(num_strips):
        x0 = max(0, i * (W // num_strips) - strip_w // 4)
        x1 = min(W, x0 + strip_w)
        strip_crop = full_img.crop((x0, 0, x1, H))
        sp = Path(tmp_dir) / f"gap_strip_{i}.png"
        strip_crop.save(str(sp))
        strip_args.append((str(sp), x0, 0))

    full_img.close()

    recovered: list[dict] = []
    found_ids: set[str] = set()

    # Run strips in parallel
    with ThreadPoolExecutor(max_workers=min(len(strip_args), 4)) as executor:
        futures = {}
        for sp, x_off, y_off in strip_args:
            futures[executor.submit(_call_gap_recovery, sp, missing_ids)] = (x_off, y_off)

        for future in as_completed(futures):
            x_off, y_off = futures[future]
            try:
                results = future.result()
                for b in results:
                    bid = (b.get("beam_id") or "").strip().upper()
                    if not bid or bid in found_ids:
                        continue
                    # Only accept IDs from our missing list
                    if bid not in [mid.upper() for mid in missing_ids]:
                        continue
                    found_ids.add(bid)
                    bbox_tile = b.get("bbox") or {}
                    recovered.append({
                        "id": bid,
                        "size": b.get("size", ""),
                        "legible": b.get("legible", True),
                        "cut_by_edge": b.get("cut_by_edge", False),
                        "raw_text": b.get("raw_text", ""),
                        "page_bbox": {
                            "x": bbox_tile.get("x", 0) + x_off,
                            "y": bbox_tile.get("y", 0) + y_off,
                            "w": bbox_tile.get("w", 0),
                            "h": bbox_tile.get("h", 0),
                        },
                        "pass_num": 4,  # Gap recovery = pass 4
                        "tile_idx": 900,
                        "confident": True,
                        "pass2_verified": False,
                        "confidence": "medium",
                    })
            except Exception as e:
                logger.error("[GAP RECOVERY] Strip worker failed: %s", e)

    return recovered


def extract_beams_from_page(img_path: Path) -> list[dict]:
    """
    Multi-pass beam extraction from a structural floor plan image.

    Pass 1: Tile the image, run all tile detections IN PARALLEL.
    Pass 2: Verify ALL beams on 3x-upscaled crop (also parallel) — catches confident-but-wrong reads.
    Conflicts (same ID at different tile locations) are resolved by size vote — no extra API calls.

    Returns list of dicts: [{id, size, confident, pass2_verified, pass_num, tile_idx, confidence, page_bbox}]
    """
    img_path = Path(img_path)

    # ---- File-level SHA-256 cache: zero model calls if same image seen before ----
    with open(str(img_path), "rb") as _f:
        _file_bytes = _f.read()
    _file_hash = hashlib.sha256(_file_bytes).hexdigest()
    if _file_hash in _FILE_RESULT_CACHE:
        cached_result = _FILE_RESULT_CACHE[_file_hash]
        logger.info("[EXTRACT] File cache hit: %s (hash=%s) → %d beams", img_path.name, _file_hash[:12], len(cached_result))
        return cached_result

    beams_by_id: dict[str, dict] = {}

    _, _model_used = _get_gemini_client()
    logger.info("[EXTRACT] Starting extraction: file=%s model=%s hash=%s", img_path.name, _model_used, _file_hash[:12])

    with tempfile.TemporaryDirectory() as tmp:
        tiles, tile_meta = _tile_image_multipass(img_path, tmp)

        # ---- Pass 1: tiles in parallel, capped to avoid Gemini rate limits ----
        raw_detections: list[dict] = []
        max_workers = min(len(tiles), 6)   # 6 concurrent max to avoid 429 rate limits
        # Enumerate tiles to pass tile_idx for provenance stamping
        indexed_tiles = [(*t, idx) for idx, t in enumerate(tiles)]
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(_process_tile, t): t for t in indexed_tiles}
            for future in as_completed(futures):
                try:
                    raw_detections.extend(future.result())
                except Exception as e:
                    logger.error("[PASS1] Tile worker failed: %s", e)

        logger.info("[PASS1] Total raw detections from %d tiles (parallel): %d", len(tiles), len(raw_detections))

        # ---- Edge sweep: narrow strips along tile boundaries to catch split labels ----
        # Beams whose labels fall exactly at tile boundaries can be missed by the
        # main grid. Generate strips centered on each internal boundary and scan them.
        W, H = tile_meta["W"], tile_meta["H"]
        t_rows, t_cols = tile_meta["tile_rows"], tile_meta["tile_cols"]
        if t_rows > 1 or t_cols > 1:
            from PIL import Image as _PIL_edge
            edge_img = _PIL_edge.open(str(img_path))
            step_w_px, step_h_px = W / t_cols, H / t_rows
            edge_strips: list[tuple] = []
            base_idx = len(tiles)

            # Horizontal boundary strips (between row pairs)
            for r in range(1, t_rows):
                y_center = int(r * step_h_px)
                strip_h = int(step_h_px * 0.25)
                y0 = max(0, y_center - strip_h)
                y1 = min(H, y_center + strip_h)
                strip = edge_img.crop((0, y0, W, y1))
                sp = Path(tmp) / f"edge_h_r{r}.png"
                strip.save(str(sp))
                edge_strips.append((str(sp), 0, y0, base_idx + len(edge_strips)))

            # Vertical boundary strips (between column pairs)
            for c in range(1, t_cols):
                x_center = int(c * step_w_px)
                strip_w = int(step_w_px * 0.25)
                x0 = max(0, x_center - strip_w)
                x1 = min(W, x_center + strip_w)
                strip = edge_img.crop((x0, 0, x1, H))
                sp = Path(tmp) / f"edge_v_c{c}.png"
                strip.save(str(sp))
                edge_strips.append((str(sp), x0, 0, base_idx + len(edge_strips)))

            edge_img.close()

            if edge_strips:
                pre_edge_count = len(raw_detections)
                with ThreadPoolExecutor(max_workers=min(len(edge_strips), 6)) as executor:
                    edge_futures = {executor.submit(_process_tile, s): s for s in edge_strips}
                    for future in as_completed(edge_futures):
                        try:
                            raw_detections.extend(future.result())
                        except Exception as e:
                            logger.error("[EDGE] Edge strip worker failed: %s", e)
                logger.info("[EDGE] Edge sweep: %d strips → %d new detections", len(edge_strips), len(raw_detections) - pre_edge_count)

        # ---- Quadrant overview pass: catch beams missed by tiling ----
        # Split the full image into 4 overlapping quadrants (50% overlap) and
        # run Pass 1 on each. This gives much better text resolution than a
        # single downscaled image, and catches beams in corners/edges.
        W, H = tile_meta["W"], tile_meta["H"]
        if W > 1400 or H > 1400:
            try:
                from PIL import Image as _PIL_full
                full_img = _PIL_full.open(str(img_path))
                already_found = {d["id"] for d in raw_detections}
                new_from_overview = 0
                mid_x, mid_y = W // 2, H // 2
                overlap_x, overlap_y = int(W * 0.15), int(H * 0.15)
                quadrants = [
                    ("q_tl", 0, 0, mid_x + overlap_x, mid_y + overlap_y),
                    ("q_tr", mid_x - overlap_x, 0, W, mid_y + overlap_y),
                    ("q_bl", 0, mid_y - overlap_y, mid_x + overlap_x, H),
                    ("q_br", mid_x - overlap_x, mid_y - overlap_y, W, H),
                ]
                quad_args = []
                for name, x0, y0, x1, y1 in quadrants:
                    quad_crop = full_img.crop((x0, y0, x1, y1))
                    qp = Path(tmp) / f"{name}.png"
                    quad_crop.save(str(qp))
                    quad_args.append((str(qp), x0, y0, len(tiles) + 200 + len(quad_args)))
                full_img.close()

                with ThreadPoolExecutor(max_workers=4) as executor:
                    quad_futures = {executor.submit(_process_tile, a): a for a in quad_args}
                    for future in as_completed(quad_futures):
                        try:
                            for det in future.result():
                                if det["id"] not in already_found:
                                    raw_detections.append(det)
                                    already_found.add(det["id"])
                                    new_from_overview += 1
                        except Exception as e:
                            logger.error("[OVERVIEW] Quadrant worker failed: %s", e)
                logger.info("[OVERVIEW] Quadrant scan found %d new beams not in tiled pass", new_from_overview)
            except Exception as e:
                logger.error("[OVERVIEW] Quadrant overview pass failed: %s", e)

        # Sort detections by tile index then beam ID so dedup clustering is
        # deterministic regardless of which parallel worker finishes first.
        raw_detections.sort(key=lambda d: (d.get("tile_idx", 0), d.get("id", "")))

        # ---- Deduplication: same beam_id + IoU > 0.3 → keep best legible reading ----
        # Same ID at truly different locations → collect all sizes, pick by majority vote
        id_all_detections: dict[str, list[dict]] = {}
        for det in raw_detections:
            id_all_detections.setdefault(det["id"], []).append(det)

        for bid, dets in id_all_detections.items():
            if len(dets) == 1:
                beams_by_id[bid] = dets[0]
                continue

            # Group into location clusters by IoU
            clusters: list[list[dict]] = []
            for det in dets:
                placed = False
                for cluster in clusters:
                    if _iou(cluster[0]["page_bbox"], det["page_bbox"]) > 0.3:
                        cluster.append(det)
                        placed = True
                        break
                if not placed:
                    clusters.append([det])

            if len(clusters) == 1:
                # All from the same physical location (tile overlap) — pick the legible one
                best = max(clusters[0], key=lambda d: (d["legible"], bool(d["size"])))
                beams_by_id[bid] = best
            else:
                # Seen at multiple distinct locations — collect size per cluster
                size_votes: dict[str, int] = {}
                for cluster in clusters:
                    cluster_best = max(cluster, key=lambda d: (d["legible"], bool(d["size"])))
                    sz = cluster_best.get("size", "")
                    if sz:
                        size_votes[sz] = size_votes.get(sz, 0) + 1

                unique_sizes = set(size_votes.keys())

                if len(unique_sizes) > 1:
                    # BUG 1 FIX: conflicting sizes across clusters — prefer the TOPMOST
                    # cluster (smallest min-y bbox). Layout labels are in the plan view
                    # (top of drawing); detail-section annotations are at the bottom.
                    # The old majority-vote caused bottom-section sizes to win silently.
                    def _cluster_min_y(cl: list) -> int:
                        return min(d["page_bbox"].get("y", 0) for d in cl)
                    topmost = min(clusters, key=_cluster_min_y)
                    best = max(topmost, key=lambda d: (d["legible"], bool(d["size"])))
                    best = best.copy()
                    best["_size_conflict"] = sorted(unique_sizes)
                    best["confident"] = False  # always flag — never silently use wrong value
                    logger.info(
                        "[DEDUP] %s size conflict %s — preferring topmost y=%d → size=%s",
                        bid, sorted(unique_sizes), _cluster_min_y(topmost), best.get("size"),
                    )
                else:
                    # Unanimous — pick from largest cluster
                    largest = max(clusters, key=len)
                    best = max(largest, key=lambda d: (d["legible"], bool(d["size"])))
                    if size_votes:
                        best = best.copy()
                        best["size"] = next(iter(size_votes))
                    logger.info("[DEDUP] %s in %d locations — unanimous size '%s'", bid, len(clusters), best.get("size"))

                beams_by_id[bid] = best

        logger.info("[DEDUP] %d unique beam IDs after dedup", len(beams_by_id))

        # ---- Pass 2: verify ALL beams on 3x-upscaled crop (parallel) ----
        # Verifying every record catches confident-but-wrong readings (e.g. "B4" read as "B14").
        needs_verify = dict(beams_by_id)
        logger.info("[PASS2] Verifying all %d beams", len(needs_verify))

        if needs_verify:
            def _verify_beam(args):
                bid, beam = args
                crop_path = _crop_and_upscale(img_path, beam["page_bbox"], tmp, pad=0.25, scale=4)
                if not crop_path:
                    return bid, None
                return bid, _call_pass2(crop_path)

            with ThreadPoolExecutor(max_workers=min(len(needs_verify), 8)) as executor:
                futures = {executor.submit(_verify_beam, item): item for item in needs_verify.items()}
                # Collect all results first, then process in sorted order so that
                # deletions and mutations happen deterministically regardless of
                # which parallel worker finishes first.
                pass2_results: list[tuple] = []
                for future in as_completed(futures):
                    try:
                        pass2_results.append(future.result())
                    except Exception as e:
                        logger.error("[PASS2] Worker failed: %s", e)
                pass2_results.sort(key=lambda r: r[0])  # sort by beam ID

                for bid, result in pass2_results:
                    if result is None:
                        beams_by_id[bid]["confident"] = False
                        beams_by_id[bid]["pass2_verified"] = False
                        beams_by_id[bid]["confidence"] = "low"
                    elif not result.get("is_beam", True):
                        # Only delete if the beam was already flagged as illegible in Pass 1.
                        # For clearly-legible beams, trust Pass 1 (crop may be too small).
                        orig_legible = beams_by_id[bid].get("legible", True)
                        if not orig_legible:
                            del beams_by_id[bid]
                            logger.info("[PASS2] %s removed — not a beam (was illegible)", bid)
                        else:
                            # Mark low-confidence but keep the detection
                            beams_by_id[bid]["confident"] = False
                            beams_by_id[bid]["pass2_verified"] = True
                            beams_by_id[bid]["confidence"] = "low"
                            beams_by_id[bid]["pass_num"] = 2
                    else:
                        beam = beams_by_id.get(bid)
                        if beam:
                            beam["size"] = result.get("size", beam["size"]) or beam["size"]
                            beam["confident"] = result.get("confident", True)
                            beam["pass2_verified"] = True
                            beam["pass_num"] = 2
                            beam["confidence"] = "high" if result.get("confident", True) else "medium"
                            if result.get("beam_id"):
                                verified_id = result["beam_id"].strip().upper()
                                if verified_id != bid:
                                    logger.info("[PASS2] ID corrected: %s → %s", bid, verified_id)
                                    beam["id"] = verified_id

        # Stamp any beams that weren't touched by Pass 2 (e.g. crop failed)
        for beam in beams_by_id.values():
            if "confident" not in beam:
                beam["confident"] = True
            if "pass2_verified" not in beam:
                beam["pass2_verified"] = False
            if "confidence" not in beam:
                beam["confidence"] = "high" if beam.get("legible", True) else "medium"

        # ---- BUG 2: VALID_ID filter — reject junk tokens -------------------------
        # Pattern: optional MB prefix + 1–3 digits + optional single letter suffix.
        # Tokens like "2B13", "HB", "80" are bbox-capture artefacts and must not
        # enter the comparison. Any rejected token that contains a valid ID as a
        # suffix is logged; the valid portion can be re-read in a future pass.
        _VALID_BEAM_ID = re.compile(r"^(MB|B)\d{1,3}[A-Z]?$")
        rejected_tokens: list[str] = []
        for _bid in list(beams_by_id.keys()):
            if not _VALID_BEAM_ID.match(_bid):
                logger.warning(
                    "[VALID_ID] Rejecting junk token '%s' (size=%s)",
                    _bid, beams_by_id[_bid].get("size"),
                )
                rejected_tokens.append(_bid)
                del beams_by_id[_bid]
        if rejected_tokens:
            logger.info("[VALID_ID] Rejected %d junk tokens: %s", len(rejected_tokens), rejected_tokens)

        # ---- BUG 3: Pass 3 — re-crop cut-edge beams with truncated sizes ----------
        # Any beam with cut_by_edge=True whose size string does not satisfy the
        # canonical grammar (e.g. "200x" or "2") is re-cropped at 30% padding and
        # 2× scale before giving up. If the re-read still fails, mark legible=False
        # so the beam routes to B-Review rather than being compared as-is.
        _SIZE_GRAMMAR = re.compile(r"^\d{2,3}(~\d{2,3})?[xX]\d{2,3}(/\d{2,3})?$")
        needs_recrop_p3 = {
            _bid: _beam for _bid, _beam in beams_by_id.items()
            if _beam.get("cut_by_edge") and not _SIZE_GRAMMAR.match(_beam.get("size", ""))
        }
        if needs_recrop_p3:
            logger.info("[PASS3] %d cut-edge beams with truncated sizes — re-cropping", len(needs_recrop_p3))
            for _bid, _beam in needs_recrop_p3.items():
                _crop = _crop_and_upscale(img_path, _beam["page_bbox"], tmp, pad=0.30, scale=2)
                if _crop:
                    _p3_result = _call_pass2(_crop)
                    if (
                        _p3_result
                        and _p3_result.get("size")
                        and _SIZE_GRAMMAR.match(_p3_result["size"])
                    ):
                        _beam["size"] = _p3_result["size"]
                        _beam["legible"] = True
                        _beam["cut_by_edge"] = False
                        logger.info("[PASS3] %s re-cropped → size=%s", _bid, _p3_result["size"])
                    else:
                        _beam["legible"] = False
                        logger.info("[PASS3] %s re-crop failed — marked legible=False", _bid)

        # ---- Gap detection + recovery pass ----
        # Find missing IDs in the B-series numeric sequence, then do a
        # targeted Gemini call on half-image crops specifically asking for
        # those beam IDs. Telling Gemini what to look for dramatically
        # improves detection in noisy/hatched areas.
        _detected_ids = set(beams_by_id.keys())
        b_nums: list[int] = []
        for bid in _detected_ids:
            m = re.match(r'^B(\d+)$', bid, re.IGNORECASE)
            if m:
                b_nums.append(int(m.group(1)))

        gaps: list[str] = []
        if b_nums:
            b_nums.sort()
            for i in range(len(b_nums) - 1):
                for n in range(b_nums[i] + 1, b_nums[i + 1]):
                    gaps.append(f"B{n}")

        if gaps:
            logger.warning(
                "[GAP CHECK] Sequence gaps in primary extraction: %s — "
                "running targeted gap recovery pass",
                gaps,
            )
            try:
                recovered = _gap_recovery_pass(img_path, gaps, tmp, tile_meta)
                for det in recovered:
                    rid = det["id"]
                    if rid not in beams_by_id:
                        beams_by_id[rid] = det
                        logger.info("[GAP RECOVERY] Recovered %s (size=%s)", rid, det.get("size"))
                if recovered:
                    logger.info("[GAP RECOVERY] Recovered %d/%d missing beams", len(recovered), len(gaps))
                else:
                    logger.info("[GAP RECOVERY] Could not recover any of %s", gaps)
            except Exception as e:
                logger.error("[GAP RECOVERY] Failed: %s", e)

    verified_beams = list(beams_by_id.values())
    logger.info("[EXTRACT] Final beam count: %d (hash=%s)", len(verified_beams), _file_hash[:12])

    _FILE_RESULT_CACHE[_file_hash] = verified_beams
    return verified_beams


def extract_reference_sections(img_path: Path) -> list[dict]:
    """
    Extract ETABS section tags from the reference model image.

    Returns list of dicts: [{tag, size_mm, orientation, legible}]
    Also adds decoded (width_mm, depth_mm) from Python math (not Gemini).
    """
    img_path = Path(img_path)
    raw = _call_reference(img_path)

    sections = []
    seen_tags: set[str] = set()
    for item in raw:
        tag = (item.get("tag") or "").strip()
        if not tag or tag in seen_tags:
            continue
        seen_tags.add(tag)

        # Decode the tag in Python — never trust Gemini's arithmetic
        decoded = _decode_etabs_tag(tag)
        if decoded:
            w_mm, d_mm = decoded
            size_mm = f"{w_mm}x{d_mm}"
        else:
            # Fall back to Gemini's size_mm field if tag decode fails
            size_mm = item.get("size_mm", "")

        sections.append({
            "tag": tag,
            "size_mm": size_mm,
            "orientation": item.get("orientation", "horizontal"),
            "legible": item.get("legible", True),
        })

    logger.info("[REFERENCE] %d unique section tags extracted", len(sections))
    return sections


def compare_and_build_report(
    drawing_beams: list[dict],
    ref_sections: list[dict],
    filename_a: str,
    filename_b: str,
) -> dict:
    """
    Pure Python comparison of drawing beams against reference sections.

    Produces the JSON structure consumed by excel_report_generator._build_*_sheet().
    All counts come from len() — never from Gemini's claimed totals.
    """
    # Build lookup: size_mm → best matching ref section tag
    size_to_tags: dict[str, list[str]] = {}
    for sec in ref_sections:
        sz = sec["size_mm"]
        if sz:
            size_to_tags.setdefault(sz, []).append(sec["tag"])

    inconsistent: list[dict] = []
    review: list[dict] = []
    could_not_correlate: list[dict] = []
    consistent: list[dict] = []

    for beam in drawing_beams:
        bid = beam.get("id", "?")
        size_str = beam.get("size", "")
        confident = beam.get("confident", True)

        # Unverified / low-confidence / size-conflict → review
        if not confident:
            if beam.get("_size_conflict"):
                remark = f"Conflicting sizes detected at different tile locations: {', '.join(beam['_size_conflict'])} — verify on drawing"
            else:
                remark = f"Size could not be confirmed — raw text: {beam.get('raw_text', '')}"
            review.append({
                "item": bid,
                "drawing_size": size_str,
                "ref_tag": "",
                "ref_size": "",
                "remark": remark,
            })
            continue

        # Tapered beam → review (requires engineer decision)
        if _is_tapered(size_str):
            # Try to find closest ref section anyway
            parsed = _parse_size(size_str)
            ref_tag = ""
            ref_size = ""
            if parsed:
                w, d = parsed
                ref_tag, ref_size = _find_best_ref(w, d, size_to_tags, ref_sections)
            review.append({
                "item": bid,
                "drawing_size": size_str,
                "ref_tag": ref_tag,
                "ref_size": ref_size,
                "remark": "Tapered/variable section in drawing vs prismatic ETABS section — requires designer confirmation",
            })
            continue

        parsed = _parse_size(size_str)
        if not parsed:
            # Cannot parse size string
            could_not_correlate.append({
                "item": bid,
                "drawing_value": size_str,
                "ref_value": "not found in reference model",
                "remark": f"Could not parse size string: '{size_str}'",
            })
            continue

        draw_w, draw_d = parsed
        draw_size_key = f"{draw_w}x{draw_d}"

        if draw_size_key in size_to_tags:
            # Exact match
            ref_tag = size_to_tags[draw_size_key][0]
            consistent.append({
                "item": bid,
                "drawing_size": size_str,
                "ref_tag": ref_tag,
                "ref_size": draw_size_key,
                "verification": "Text match",
            })
        else:
            # Look for partial match (same depth, different width, or vice versa)
            best_tag, best_size, deviation = _find_closest_ref(draw_w, draw_d, ref_sections)
            if best_tag:
                inconsistent.append({
                    "item": bid,
                    "drawing_size": size_str,
                    "ref_tag": best_tag,
                    "ref_size": best_size,
                    "deviation": deviation,
                    "location": "",
                    "verification": "Text match",
                })
            else:
                could_not_correlate.append({
                    "item": bid,
                    "drawing_value": size_str,
                    "ref_value": "not found in reference model",
                    "remark": f"No ETABS section with {draw_w}×{draw_d}mm dimensions",
                })

    # ---- Gap check: find missing beam numbers (B-series and MB-series) ----
    b_nums: set[int] = set()
    mb_nums: set[int] = set()
    for b in drawing_beams:
        bid = b.get("id", "").upper()
        m_b = re.match(r"^B(\d+)$", bid)
        m_mb = re.match(r"^MB(\d+)$", bid)
        if m_b:
            b_nums.add(int(m_b.group(1)))
        elif m_mb:
            mb_nums.add(int(m_mb.group(1)))

    not_detected: list[str] = []
    if b_nums:
        for n in range(1, max(b_nums) + 1):
            if n not in b_nums:
                not_detected.append(f"B{n}")
    if mb_nums:
        for n in range(1, max(mb_nums) + 1):
            if n not in mb_nums:
                not_detected.append(f"MB{n}")

    total_compared = len(consistent) + len(inconsistent) + len(review) + len(could_not_correlate)

    logger.info(
        "[COMPARE] consistent=%d inconsistent=%d review=%d could_not_correlate=%d not_detected=%d",
        len(consistent), len(inconsistent), len(review), len(could_not_correlate), len(not_detected),
    )

    return {
        "summary": {
            "title": "Beam Cross-Reference Comparison",
            "drawing_a": filename_a,
            "drawing_b": filename_b,
            "total_detected": len(drawing_beams),
            "not_detected": not_detected,
            "not_detected_count": len(not_detected),
            "total_compared": total_compared,
            "consistent_count": len(consistent),
            "inconsistent_count": len(inconsistent),
            "review_count": len(review),
            "could_not_correlate_count": len(could_not_correlate),
        },
        "inconsistent": inconsistent,
        "review": review,
        "could_not_correlate": could_not_correlate,
        "consistent": consistent,
    }


# ---------------------------------------------------------------------------
# Internal helpers for comparison
# ---------------------------------------------------------------------------

def _find_best_ref(w: int, d: int, size_to_tags: dict, ref_sections: list[dict]) -> tuple[str, str]:
    """Find the closest matching reference section. Returns (tag, size_mm)."""
    key = f"{w}x{d}"
    if key in size_to_tags:
        return size_to_tags[key][0], key
    # Try closest by depth
    for sec in ref_sections:
        decoded = _decode_etabs_tag(sec["tag"])
        if decoded and decoded[1] == d:
            return sec["tag"], sec["size_mm"]
    return "", ""


def _find_closest_ref(draw_w: int, draw_d: int, ref_sections: list[dict]) -> tuple[str, str, str]:
    """
    Find best partial-match reference section and build a deviation description.
    Returns (tag, size_mm, deviation_description) or ("", "", "") if nothing close.
    """
    best_tag = ""
    best_size = ""
    best_deviation = ""
    best_score = float("inf")

    for sec in ref_sections:
        decoded = _decode_etabs_tag(sec["tag"])
        if not decoded:
            # Fall back to parsing sec["size_mm"]
            decoded = _parse_size(sec["size_mm"])
        if not decoded:
            continue
        ref_w, ref_d = decoded
        # Score = total absolute difference in mm
        score = abs(draw_w - ref_w) + abs(draw_d - ref_d)
        if score < best_score:
            best_score = score
            best_tag = sec["tag"]
            best_size = sec["size_mm"]
            parts = []
            if draw_w != ref_w:
                parts.append(f"Width {draw_w}mm in drawing vs {ref_w}mm in ETABS")
            if draw_d != ref_d:
                parts.append(f"Depth {draw_d}mm in drawing vs {ref_d}mm in ETABS")
            best_deviation = "; ".join(parts) if parts else f"{draw_w}×{draw_d} vs {ref_w}×{ref_d}"

    # Only return as inconsistent if reasonably close (within 100mm on each dimension)
    if best_tag:
        decoded = _decode_etabs_tag(best_tag) or _parse_size(best_size)
        if decoded:
            ref_w, ref_d = decoded
            if abs(draw_w - ref_w) <= 200 and abs(draw_d - ref_d) <= 200:
                return best_tag, best_size, best_deviation

    return "", "", ""
