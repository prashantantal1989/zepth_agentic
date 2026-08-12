"""
Pure-Python comparison engine for beam drawing cross-reference.

NO Gemini calls anywhere in this module. All logic is deterministic Python.

Public API
----------
normalize(raw_extraction, doc_type) -> dict[beam_id, {"size", "low_confidence"}]
compare(main_dict, ref_dict, main_type, ref_type)  -> CompareResult dict
    CompareResult keys:
      strategy:            "id_join" | "size_class" | "none"
      status:              "OK" | "REFERENCE NOT PARSED - comparison not performed"
      summary:             {title, drawing_a, drawing_b, total_compared}
      inconsistent:        [...]
      review:              [...]
      could_not_correlate: [...]
      consistent:          [...]

Strategy routing
----------------
  main=layout_plan  + ref=beam_details  → id_join
  main=layout_plan  + ref=etabs_export  → size_class
  anything else                         → id_join  (fallback)

Guard
-----
  If len(ref_dict) < max(3, 0.20 * len(main_dict)):
    return status "REFERENCE NOT PARSED - comparison not performed", strategy "none"

Size normalisation
------------------
  "230x600", "230X600", "230×600" all normalise to "230x600".
  Tapered "400~150x600" keeps the ~ and is always routed to REVIEW.
  Stepped "200x600/400" is matched if BOTH sides have same value; otherwise REVIEW.
"""

from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)

_STATUS_NOT_PARSED = "REFERENCE NOT PARSED - comparison not performed"


# ─────────────────────────────────────────────────────────────────────────────
# Size helpers
# ─────────────────────────────────────────────────────────────────────────────

def _norm(s: str) -> str:
    """Normalise a size string to lowercase WxD (or W~W2xD for tapered)."""
    return s.strip().lower().replace("×", "x").replace(" ", "")


def _is_tapered(s: str) -> bool:
    return "~" in s


def _parse_dims(s: str) -> tuple[int, int] | None:
    """Parse "WxD" → (W, D). Returns None for tapered or malformed strings."""
    s = _norm(s)
    if _is_tapered(s):
        return None
    m = re.match(r"^(\d+)x(\d+)(?:/\d+)?$", s)   # allow stepped suffix /D2
    if m:
        return int(m.group(1)), int(m.group(2))
    return None


def _sizes_equal(a: str, b: str) -> bool:
    """True if two size strings normalise to the same WxD (ignoring /D2 for stepped)."""
    na, nb = _norm(a), _norm(b)
    if na == nb:
        return True
    # Treat stepped "WxD1/D2" equal if base WxD matches
    pa, pb = _parse_dims(na), _parse_dims(nb)
    if pa and pb:
        return pa == pb
    return False


def _deviation(main_size: str, ref_size: str) -> str:
    """Human-readable deviation description."""
    pm = _parse_dims(main_size)
    pr = _parse_dims(ref_size)
    if pm and pr:
        parts = []
        if pm[0] != pr[0]:
            parts.append(f"Width {pm[0]}mm in drawing vs {pr[0]}mm in reference")
        if pm[1] != pr[1]:
            parts.append(f"Depth {pm[1]}mm in drawing vs {pr[1]}mm in reference")
        return "; ".join(parts) if parts else f"{main_size} vs {ref_size}"
    return f"{main_size} vs {ref_size}"


# ─────────────────────────────────────────────────────────────────────────────
# normalize()
# ─────────────────────────────────────────────────────────────────────────────

def normalize(raw_extraction: list[dict], doc_type: str) -> dict[str, dict]:
    """
    Convert raw Gemini extraction output into a uniform dict:
        {beam_id: {"size": str, "low_confidence": bool}}

    Parameters
    ----------
    raw_extraction : list[dict]
        For layout_plan  : output of extract_beams_from_page() — each dict has
                           keys id, size, confident, pass2_verified …
        For beam_details : already post-processed by expand_beam_detail_groups()
                           (a dict, not a list)
        For etabs_export : output of extract_reference_sections() — each dict has
                           keys tag, size_mm, legible …

    Returns {beam_id: {"size": str, "low_confidence": bool}}
    """
    if doc_type == "beam_details":
        # raw_extraction is already {id: {size, low_confidence}} from expand_beam_detail_groups
        if isinstance(raw_extraction, dict):
            return raw_extraction
        # Shouldn't happen, but handle gracefully
        logger.warning("beam_details normalize() received a list instead of dict")
        return {}

    result: dict[str, dict] = {}

    if doc_type == "layout_plan":
        for item in (raw_extraction or []):
            bid  = (item.get("id") or item.get("beam_id") or "").strip()
            size = (item.get("size") or "").strip()
            conf = bool(item.get("confident", True))
            if not bid or not size:
                continue
            if bid in result:
                existing = result[bid]["size"]
                if not _sizes_equal(existing, size):
                    logger.warning("layout_plan: beam %s has conflicting sizes %s vs %s", bid, existing, size)
                    result[bid]["low_confidence"] = True
                elif not conf:
                    result[bid]["low_confidence"] = True
            else:
                result[bid] = {"size": size, "low_confidence": not conf}

    elif doc_type == "etabs_export":
        for item in (raw_extraction or []):
            tag     = (item.get("tag") or "").strip()
            size_mm = (item.get("size_mm") or "").strip()
            legible = bool(item.get("legible", True))
            if not tag or not size_mm:
                continue
            if tag in result:
                existing = result[tag]["size"]
                if not _sizes_equal(existing, size_mm):
                    result[tag]["low_confidence"] = True
            else:
                result[tag] = {"size": size_mm, "low_confidence": not legible}

    else:
        logger.warning("normalize(): unknown doc_type=%s, returning empty dict", doc_type)

    return result


# ─────────────────────────────────────────────────────────────────────────────
# compare()
# ─────────────────────────────────────────────────────────────────────────────

def compare(
    main_dict:  dict[str, dict],
    ref_dict:   dict[str, dict],
    main_type:  str,
    ref_type:   str,
    filename_a: str = "",
    filename_b: str = "",
) -> dict:
    """
    Compare two normalised dicts and return a structured comparison result.

    Strategy:
      layout_plan + beam_details  → id_join
      layout_plan + etabs_export  → size_class
      otherwise                   → id_join (fallback)
    """
    n_main = len(main_dict)
    n_ref  = len(ref_dict)

    # Guard: reference extraction failed
    threshold = max(3, int(0.20 * n_main))
    if n_ref < threshold:
        logger.warning(
            "Reference extraction returned only %d elements (threshold %d). "
            "Suppressing comparison.", n_ref, threshold,
        )
        return {
            "strategy": "none",
            "status":   _STATUS_NOT_PARSED,
            "summary":  {
                "title":          "Comparison not performed — reference not parsed",
                "drawing_a":      filename_a,
                "drawing_b":      filename_b,
                "total_compared": 0,
            },
            "inconsistent":        [],
            "review":              [],
            "could_not_correlate": [],
            "consistent":          [],
        }

    # Provenance guard: catch main-side beams contaminated with reference source_doc
    _contamination = [bid for bid, v in main_dict.items() if v.get("_source_doc") == "reference"]
    if _contamination:
        logger.error(
            "PROVENANCE VIOLATION: %d main-side beams have reference source_doc: %s",
            len(_contamination), _contamination[:10],
        )
        raise ValueError(f"Main dict contamination detected: {_contamination[:5]}")

    # Choose strategy
    if main_type == "layout_plan" and ref_type == "etabs_export":
        strategy = "size_class"
    else:
        strategy = "id_join"

    logger.info(
        "compare(): strategy=%s  main=%s(%d)  ref=%s(%d)",
        strategy, main_type, n_main, ref_type, n_ref,
    )

    if strategy == "id_join":
        result = _compare_id_join(main_dict, ref_dict)
    else:
        result = _compare_size_class(main_dict, ref_dict)

    result["strategy"]           = strategy
    result["status"]             = "OK"
    result["summary"]["drawing_a"] = filename_a
    result["summary"]["drawing_b"] = filename_b
    result["summary"]["total_compared"] = (
        len(result["inconsistent"])
        + len(result["review"])
        + len(result["could_not_correlate"])
        + len(result["consistent"])
    )

    return result


# ─────────────────────────────────────────────────────────────────────────────
# id_join strategy
# ─────────────────────────────────────────────────────────────────────────────

def _compare_id_join(main_dict: dict, ref_dict: dict) -> dict:
    inconsistent: list[dict] = []
    review:       list[dict] = []
    corr:         list[dict] = []
    consistent:   list[dict] = []

    # Beams in main but not in ref → could_not_correlate
    # Beams in ref but not in main → also could_not_correlate (note separately)
    ref_ids_seen: set[str] = set()

    # Compute the expected beam number range from main drawing
    # (used later to distinguish "extraction gap" from "not in reference")
    _beam_nums_main = [
        int(re.search(r'\d+', bid).group())
        for bid in main_dict
        if re.search(r'\d+', bid)
    ]
    max_beam_num = max(_beam_nums_main, default=0)

    for bid, mdata in sorted(main_dict.items()):
        ms = mdata["size"]
        lc = mdata.get("low_confidence", False)

        if bid not in ref_dict:
            corr.append({
                "item":          bid,
                "drawing_value": ms,
                "ref_value":     "not found in reference",
                "remark":        "Beam ID not present in reference document",
            })
            continue

        ref_ids_seen.add(bid)
        rs   = ref_dict[bid]["size"]
        r_lc = ref_dict[bid].get("low_confidence", False)

        # Tapered beam on either side → review (cannot auto-verify)
        if _is_tapered(ms) or _is_tapered(rs):
            if _is_tapered(ms) and _is_tapered(rs) and _norm(ms) == _norm(rs):
                # Both sides tapered AND matching → consistent
                consistent.append({
                    "item":         bid,
                    "drawing_size": ms,
                    "ref_tag":      bid,
                    "ref_size":     rs,
                    "verification": "ID match",
                })
            else:
                review.append({
                    "item":         bid,
                    "drawing_size": ms,
                    "ref_tag":      bid,
                    "ref_size":     rs,
                    "remark":       (
                        "Tapered section requires designer confirmation"
                        if _is_tapered(ms)
                        else "Stepped/tapered section in reference requires confirmation"
                    ),
                })
            continue

        # Low confidence read → review
        if lc or r_lc:
            review.append({
                "item":         bid,
                "drawing_size": ms,
                "ref_tag":      bid,
                "ref_size":     rs,
                "remark":       "Size read with low confidence — verify manually",
            })
            continue

        # Size comparison
        if _sizes_equal(ms, rs):
            consistent.append({
                "item":         bid,
                "drawing_size": ms,
                "ref_tag":      bid,
                "ref_size":     rs,
                "verification": "ID match",
            })
        else:
            inconsistent.append({
                "item":         bid,
                "drawing_size": ms,
                "ref_tag":      bid,
                "ref_size":     rs,
                "deviation":    _deviation(ms, rs),
                "location":     "",
                "verification": "ID match",
            })

    # Beams in ref but not in main
    for bid in sorted(ref_dict.keys()):
        if bid not in main_dict:
            _m = re.search(r'\d+', bid)
            _beam_num = int(_m.group()) if _m else None
            if _beam_num and _beam_num <= max_beam_num:
                _remark = "NOT DETECTED on main drawing (extraction gap) — verify beam exists on layout"
            else:
                _remark = "Beam ID present in reference but not in main drawing"
            corr.append({
                "item":          bid,
                "drawing_value": "not found in main drawing",
                "ref_value":     ref_dict[bid]["size"],
                "remark":        _remark,
            })

    return {
        "summary":             {"title": "Beam Section Cross-Reference — ID Join"},
        "inconsistent":        inconsistent,
        "review":              review,
        "could_not_correlate": corr,
        "consistent":          consistent,
    }


# ─────────────────────────────────────────────────────────────────────────────
# size_class strategy (layout vs ETABS)
# ─────────────────────────────────────────────────────────────────────────────

def _compare_size_class(main_dict: dict, ref_dict: dict) -> dict:
    """
    Match each main beam to ETABS section types by size.
    ref_dict keys are ETABS tags; ref_dict values have "size" (decoded mm string).
    """
    inconsistent: list[dict] = []
    review:       list[dict] = []
    corr:         list[dict] = []
    consistent:   list[dict] = []

    # Build inverted index: normalised_size → list of tags
    size_to_tags: dict[str, list[str]] = {}
    for tag, tdata in ref_dict.items():
        ns = _norm(tdata["size"])
        size_to_tags.setdefault(ns, []).append(tag)

    ref_sizes = set(size_to_tags.keys())

    for bid, mdata in sorted(main_dict.items()):
        ms = mdata["size"]
        lc = mdata.get("low_confidence", False)
        nms = _norm(ms)

        # Tapered → review
        if _is_tapered(ms):
            # Find closest ref size by width
            pm = _parse_dims(ms.split("~")[0] + "x" + ms.split("x")[-1])
            nearest_tag, nearest_size = _find_nearest_size(pm, size_to_tags) if pm else (None, None)
            review.append({
                "item":         bid,
                "drawing_size": ms,
                "ref_tag":      nearest_tag or "—",
                "ref_size":     nearest_size or "—",
                "remark":       "Tapered section in drawing vs prismatic ETABS section — confirm with structural consultant",
            })
            continue

        # Low confidence → review
        if lc:
            nearest_tag, nearest_size = _find_nearest_size(_parse_dims(nms), size_to_tags)
            review.append({
                "item":         bid,
                "drawing_size": ms,
                "ref_tag":      nearest_tag or "—",
                "ref_size":     nearest_size or "—",
                "remark":       "Size read with low confidence — verify manually",
            })
            continue

        # Exact match
        if nms in ref_sizes:
            tags = size_to_tags[nms]
            consistent.append({
                "item":         bid,
                "drawing_size": ms,
                "ref_tag":      tags[0],
                "ref_size":     ref_dict[tags[0]]["size"],
                "verification": "Size class match",
            })
            continue

        # No exact match — find closest by parsed dims
        pm = _parse_dims(nms)
        nearest_tag, nearest_size = _find_nearest_size(pm, size_to_tags)

        if nearest_tag:
            # Partial match → inconsistent
            inconsistent.append({
                "item":         bid,
                "drawing_size": ms,
                "ref_tag":      nearest_tag,
                "ref_size":     nearest_size,
                "deviation":    _deviation(ms, nearest_size),
                "location":     "",
                "verification": "Size class match (closest)",
            })
        else:
            corr.append({
                "item":          bid,
                "drawing_value": ms,
                "ref_value":     "not found in reference model",
                "remark":        "No ETABS section with this size exists in the reference",
            })

    return {
        "summary":             {"title": "Beam Section Cross-Reference — Size Class"},
        "inconsistent":        inconsistent,
        "review":              review,
        "could_not_correlate": corr,
        "consistent":          consistent,
    }


def _find_nearest_size(
    pm: tuple[int, int] | None,
    size_to_tags: dict[str, list[str]],
) -> tuple[str | None, str | None]:
    """Find the ETABS tag whose size is closest to pm=(W,D) by Manhattan distance."""
    if pm is None:
        return None, None

    best_tag  = None
    best_size = None
    best_dist = float("inf")

    for ns, tags in size_to_tags.items():
        pr = _parse_dims(ns)
        if pr is None:
            continue
        dist = abs(pr[0] - pm[0]) + abs(pr[1] - pm[1])
        if dist < best_dist:
            best_dist = dist
            best_tag  = tags[0]
            best_size = f"{pr[0]}x{pr[1]}"

    return best_tag, best_size
