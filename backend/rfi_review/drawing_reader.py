"""On-demand drawing reader — PyMuPDF text + gpt-4o-mini vision."""
from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import re
from typing import Any

import fitz  # PyMuPDF
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from backend.config import get_settings
from backend.rfi_review.constants import AI_DRAWING_CAP
from backend.rfi_review.prompts import VISION_SYSTEM, VISION_USER
from backend.rfi_review import api_helpers as dr_tools

logger = logging.getLogger(__name__)

_LEVEL_RE = re.compile(r"\b(?:LEVEL|LVL|FLOOR|FL|L)\s*[-_ ]?\s*([0-9BGM]{1,3})\b", re.IGNORECASE)
_GRID_RE = re.compile(r"\bGRID\s+([A-Z][0-9]{1,2})\b", re.IGNORECASE)

# Drawing sheets are large-format (≥ A3); text documents are A4/letter (max 842pt).
DRAWING_MIN_PAGE_PT = 1150

# Values the vision model echoes from the prompt's former example — never real
_VISION_LEVEL_ECHOES = {"FL+2800", "Beam soffit FL+2350"}


def _clean_levels(vision_levels, fallback: list) -> list:
    lv = [x for x in (vision_levels or []) if isinstance(x, str) and x not in _VISION_LEVEL_ECHOES and not x.startswith("only levels")]
    return lv or fallback
_DOC_NUM_RE = re.compile(r"\b[A-Z]{1,5}\d{0,3}(?:-[A-Z0-9]{1,6}){2,6}\b")
_SHEET_REV_RE = re.compile(r"\b(?:REV|REVISION)[\s.:-]*([A-Z0-9]{1,3})\b", re.IGNORECASE)


def _extract_title_block(page) -> str:
    rect = page.rect
    bottom = fitz.Rect(rect.x0, rect.y0 + rect.height * 0.85, rect.x1, rect.y1)
    txt = page.get_text(clip=bottom).strip()
    if len(txt) < 30:
        right = fitz.Rect(rect.x0 + rect.width * 0.75, rect.y0, rect.x1, rect.y1)
        txt = page.get_text(clip=right).strip()
    return txt[:1500]


def _extract_levels(txt: str) -> list:
    return list({m.group(0) for m in _LEVEL_RE.finditer(txt)})[:10]


def _extract_grids(txt: str) -> list:
    return list({m.group(1) for m in _GRID_RE.finditer(txt)})[:20]


async def _call_vision(png_b64: str, rfi_title: str, rfi_description: str, doc_number: str,
                       revision: str, title_block: str, discipline: str = "",
                       project_name: str = "") -> dict:
    settings = get_settings()
    llm = ChatOpenAI(
        model=settings.rfi_vision_model,
        temperature=0,
        max_tokens=1000,
        api_key=settings.openai_api_key,
    )
    vision_user = VISION_USER.format(
        doc_number=doc_number,
        revision=revision,
        discipline=discipline,
        project_name=project_name,
        title_block=(title_block or "")[:300],
        rfi_title=rfi_title,
        rfi_description=(rfi_description or "")[:400],
    )
    msg = HumanMessage(
        content=[
            {"type": "text", "text": vision_user},
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{png_b64}", "detail": "high"},
            },
        ]
    )
    try:
        resp = await llm.ainvoke([SystemMessage(content=VISION_SYSTEM), msg])
        raw = re.sub(r"^```(?:json)?|```$", "", resp.content.strip(), flags=re.MULTILINE).strip()
        return json.loads(raw)
    except Exception as e:
        logger.warning("vision parse failed: %s", e)
        return {"key_finding": "Text extraction only — vision unavailable.", "answers_rfi": "no"}


async def _read_single_drawing(doc_meta: dict, rfi_title: str, rfi_description: str,
                               auth, project_id: int) -> dict | None:
    doc_id = doc_meta.get("id") or doc_meta.get("document_id")
    doc_number = doc_meta.get("doc_number") or doc_meta.get("document_number", "")
    revision = doc_meta.get("revision", "")
    try:
        pdf_bytes = await asyncio.to_thread(
            dr_tools.download_doc_details,
            project_id=project_id,
            document_id=doc_id,
            auth=auth,
        )
        if not pdf_bytes:
            return None
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        if doc.page_count == 0:
            return None
        page = doc.load_page(0)
        title_block = _extract_title_block(page)
        full_text = page.get_text()
        levels = _extract_levels(full_text + " " + title_block)
        grids = _extract_grids(full_text + " " + title_block)
        pix = page.get_pixmap(dpi=150)
        png_b64 = base64.b64encode(pix.tobytes("png")).decode("ascii")
        doc.close()
    except Exception as e:
        logger.warning("pdf read failed for %s: %s", doc_id, e)
        return {"doc_number": doc_number, "revision": revision, "fetch_failed": True}

    vision = await _call_vision(
        png_b64, rfi_title, rfi_description, doc_number, revision, title_block,
        discipline=doc_meta.get("discipline", ""),
        project_name=doc_meta.get("project_name", ""),
    )
    return {
        "doc_number": doc_number,
        "revision": revision,
        "discipline": doc_meta.get("discipline", ""),
        "transmittal_ref": doc_meta.get("transmittal_ref", ""),
        "date_transmitted": doc_meta.get("date_transmitted", ""),
        "title_block": title_block[:400],
        "levels": _clean_levels(vision.get("levels_and_datums"), levels),
        "grids": grids,
        "vision": vision,
        "key_finding": vision.get("key_finding", ""),
        "answers_rfi": vision.get("answers_rfi", "no"),
        "drawing_type": vision.get("drawing_type", ""),
        "area_covered": vision.get("area_covered", ""),
        "rfi_relevant_elements": vision.get("rfi_relevant_elements", []),
        "conflicts_visible": vision.get("conflicts_visible"),
        "revision_cloud_notes": vision.get("revision_cloud_notes"),
    }


async def read_drawing_from_bytes(
    *,
    pdf_bytes: bytes,
    name: str,
    rfi_title: str,
    rfi_description: str,
    max_pages: int = 3,
) -> list[dict]:
    """Vision-analyze an UPLOADED drawing PDF (RFI attachment already in memory).

    Same treatment `_read_single_drawing` gives register drawings — title block,
    levels/grids, vision findings against the RFI question — so uploaded drawings
    are actually reviewed, not just text-scraped. Returns one analysis per
    drawing-sized page (up to max_pages); non-drawing pages are skipped.
    """
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception as e:
        logger.warning("[DRAWING-READER] uploaded %r: open failed: %s", name, e)
        return []
    analyses: list[dict] = []
    try:
        for i in range(min(doc.page_count, max_pages)):
            page = doc.load_page(i)
            if max(page.rect.width, page.rect.height) < DRAWING_MIN_PAGE_PT:
                continue
            title_block = _extract_title_block(page)
            full_text = page.get_text()
            levels = _extract_levels(full_text + " " + title_block)
            grids = _extract_grids(full_text + " " + title_block)
            tb_m = _DOC_NUM_RE.search(title_block)
            num_m = tb_m or _DOC_NUM_RE.search(name)
            doc_number = num_m.group(0) if num_m else name
            # A number recovered from the FILENAME is the same for every sheet in
            # the file — suffix the page so multi-sheet uploads don't collide.
            if not tb_m and doc.page_count > 1:
                doc_number = f"{doc_number} (sheet {i + 1})"
            rev_m = _SHEET_REV_RE.search(title_block)
            revision = rev_m.group(1) if rev_m else ""
            pix = page.get_pixmap(dpi=150)
            png_b64 = base64.b64encode(pix.tobytes("png")).decode("ascii")
            vision = await _call_vision(
                png_b64, rfi_title, rfi_description, doc_number, revision, title_block,
            )
            analyses.append({
                "doc_number": doc_number,
                "revision": revision,
                "discipline": "",
                "transmittal_ref": "RFI attachment (uploaded)",
                "date_transmitted": "",
                "title_block": title_block[:400],
                "levels": _clean_levels(vision.get("levels_and_datums"), levels),
                "grids": grids,
                "vision": vision,
                "key_finding": vision.get("key_finding", ""),
                "answers_rfi": vision.get("answers_rfi", "no"),
                "drawing_type": vision.get("drawing_type", ""),
                "area_covered": vision.get("area_covered", ""),
                "rfi_relevant_elements": vision.get("rfi_relevant_elements", []),
                "conflicts_visible": vision.get("conflicts_visible"),
                "revision_cloud_notes": vision.get("revision_cloud_notes"),
                "source": "rfi_attachment",
            })
            logger.info(
                "[DRAWING-READER] uploaded %r p%d analyzed: doc_number=%r answers_rfi=%s",
                name, i + 1, doc_number, analyses[-1]["answers_rfi"],
            )
    except Exception as e:
        logger.warning("[DRAWING-READER] uploaded %r: analysis failed: %s", name, e)
    finally:
        doc.close()
    return analyses


async def fetch_and_read_drawings(
    *,
    auth,
    project_id: int,
    user_id: int,
    discipline: str,
    floors: list,
    drawing_refs: list,
    rfi_title: str,
    rfi_description: str,
    ifc_docs: dict,
) -> tuple[list, list]:
    """Return (analyses, skipped)."""
    skipped: list = []
    candidates: list[dict] = []

    logger.info(
        "[DRAWING-READER] discipline=%r floors=%s ifc_whitelist=%d doc(s)",
        discipline, floors, len(ifc_docs),
    )

    # Path 1: explicit drawing refs
    if drawing_refs:
        for ref in drawing_refs:
            try:
                d = await asyncio.to_thread(
                    dr_tools.get_doc_by_number, project_id=project_id, doc_number=ref, auth=auth
                )
            except Exception:
                d = None
            if not d:
                skipped.append({"ref": ref, "reason": "not_found"})
                continue
            doc_id = d.get("id") or d.get("document_id")
            if doc_id not in ifc_docs:
                skipped.append({"ref": ref, "reason": "not_ifc"})
                continue
            meta = {**d, **ifc_docs[doc_id]}
            candidates.append(meta)
    else:
        # Path 2: iterate IFC whitelist → call document-register/details for each doc
        # → filter by discipline (from details.discipline) and level name (from details.doc_details)
        detail_tasks = [
            asyncio.to_thread(
                dr_tools.get_document_details,
                project_id=project_id,
                document_id=doc_id,
                auth=auth,
            )
            for doc_id in ifc_docs.keys()
        ]
        details_results = await asyncio.gather(*detail_tasks, return_exceptions=True)

        disc_lower = (discipline or "").lower()
        for doc_id, detail in zip(list(ifc_docs.keys()), details_results):
            if isinstance(detail, Exception) or not detail:
                logger.debug("[DRAWING-READER] details fetch failed for doc_id=%s", doc_id)
                continue
            # Discipline filter (partial match, case-insensitive)
            doc_disc = (detail.get("discipline") or "").lower()
            if disc_lower and doc_disc:
                if disc_lower not in doc_disc and doc_disc not in disc_lower:
                    continue
            candidates.append({**detail, **ifc_docs[doc_id], "id": doc_id})

        logger.info(
            "[DRAWING-READER] IFC whitelist: %d docs → %d passed discipline=%r level=%s filter",
            len(ifc_docs), len(candidates), discipline, floors,
        )

    # IFC bypass: if whitelist was empty and no explicit refs, fall back to all project drawings
    if not candidates and not ifc_docs and not drawing_refs:
        logger.warning(
            "[DRAWING-READER] IFC bypass: whitelist is empty — fetching all project drawings via filter_docs"
        )
        try:
            all_docs_resp = await asyncio.to_thread(dr_tools.filter_docs, project_id=project_id, auth=auth)
            doc_list = (all_docs_resp.get("data") or []) if isinstance(all_docs_resp, dict) else []
            disc_lower = (discipline or "").lower()
            for d in doc_list:
                doc_disc = (d.get("discipline") or "").lower()
                if disc_lower and doc_disc and disc_lower not in doc_disc and doc_disc not in disc_lower:
                    continue
                candidates.append(d)
            logger.info("[DRAWING-READER] IFC bypass: %d candidate drawings from filter_docs", len(candidates))
        except Exception as _exc:
            logger.warning("[DRAWING-READER] IFC bypass filter_docs failed: %s", _exc)

    if len(candidates) > AI_DRAWING_CAP:
        for extra in candidates[AI_DRAWING_CAP:]:
            skipped.append({"ref": extra.get("doc_number"), "reason": "cap_reached"})
        candidates = candidates[:AI_DRAWING_CAP]

    tasks = [
        _read_single_drawing(c, rfi_title, rfi_description, auth, project_id)
        for c in candidates
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    analyses: list = []
    for r in results:
        if isinstance(r, Exception) or not r:
            continue
        if r.get("fetch_failed"):
            skipped.append({"ref": r.get("doc_number"), "reason": "fetch_failed"})
            continue
        analyses.append(r)
    return analyses, skipped
