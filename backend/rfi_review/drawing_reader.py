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
        max_tokens=400,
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
        "levels": vision.get("levels_and_datums", levels),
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
        # Path 2: filterDocs by discipline, with IFC-only fallback
        def _collect_ifc_candidates(docs: list) -> list:
            found = []
            for i, d in enumerate(docs or []):
                doc_id = d.get("id") or d.get("document_id")
                if i == 0:
                    logger.info(
                        "[DRAWING-READER] filterDocs doc[0] keys=%s id=%s document_id=%s doc_number=%s",
                        list(d.keys()), d.get("id"), d.get("document_id"), d.get("doc_number"),
                    )
                    logger.info("[DRAWING-READER] IFC whitelist has %d entries, sample keys: %s",
                                len(ifc_docs), list(ifc_docs.keys())[:5])
                if doc_id not in ifc_docs:
                    if i < 3:
                        logger.debug("[DRAWING-READER] doc %s (id=%s) NOT in IFC whitelist",
                                     d.get("doc_number"), doc_id)
                    continue
                floor_val = d.get("floor") or d.get("level") or d.get("location")
                if floors and floor_val and floor_val not in floors and "ALL" not in floors:
                    continue
                found.append({**d, **ifc_docs[doc_id]})
            return found

        try:
            docs = await asyncio.to_thread(
                dr_tools.fetch_all_pages_filter_docs,
                project_id=project_id,
                discipline=discipline,
                auth=auth,
            )
        except Exception as e:
            logger.warning("filterDocs failed: %s", e)
            docs = []

        logger.info("[DRAWING-READER] filterDocs(discipline=%r) returned %d doc(s)", discipline, len(docs or []))
        candidates = _collect_ifc_candidates(docs)

        # Fallback: discipline tag in doc register may differ from RFI discipline.
        # If no IFC docs found, retry without discipline filter and rely solely on IFC gate.
        if not candidates and discipline:
            logger.warning(
                "[DRAWING-READER] 0 IFC docs matched discipline=%r — retrying without discipline filter "
                "(IFC gate is authoritative)", discipline,
            )
            try:
                all_docs = await asyncio.to_thread(
                    dr_tools.fetch_all_pages_filter_docs,
                    project_id=project_id,
                    discipline=None,
                    auth=auth,
                )
            except Exception as e:
                logger.warning("[DRAWING-READER] Undisciplined filterDocs failed: %s", e)
                all_docs = []
            logger.info("[DRAWING-READER] Undisciplined filterDocs returned %d doc(s)", len(all_docs or []))
            candidates = _collect_ifc_candidates(all_docs)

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
