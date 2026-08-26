"""Document-control profile extraction — one mini-LLM call per read document.

Construction documents open with a document-control page (submittal form,
transmittal sheet, title page) naming the client, consultant, contractor,
submittal number, approval action and the consultant's comments. That page is
A4-sized, so the vision drawing reader skips it and its facts survive only as
raw text inside the draft context. This module turns it into a structured
profile the report and the UI can present per document.
"""
from __future__ import annotations

import base64
import json
import logging
import re

import fitz  # PyMuPDF
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from backend.config import get_settings

logger = logging.getLogger(__name__)

# Below this the text is a stub (failed extraction / image-only page) — nothing
# worth a profile call.
_MIN_TEXT_CHARS = 200
_MAX_TEXT_CHARS = 6000

PROFILE_SYSTEM = """You extract document-control metadata from the text of a \
construction document (shop drawing submittal, transmittal, specification, \
report). Return ONLY valid JSON. No markdown, no explanation.

Rules:
- Extract ONLY what the text states. Never invent or guess a value.
- OMIT any field that is not present in the text (do not output null/empty).
- consultant_comments: the review comments written ON the document (e.g. a
  consultant's numbered revise-and-resubmit comments), verbatim, one string per
  comment.
- approval_action: the marked/ticked action with its code if shown, e.g.
  "Revised and Resubmit (C)" or "Approved as Noted (B)".
- drawings_listed: the drawing schedule rows on the form (number, revision,
  title/description).
"""

PROFILE_USER = """Document file name: {name}

Document text (first pages):
{text}

Return JSON with any of these fields that the text supports:
{{
  "document_type": "e.g. Shop Drawing Submittal, Transmittal, Specification, Report",
  "project_name": "...",
  "project_no": "...",
  "client": "...",
  "consultant": "...",
  "contractor": "...",
  "submittal_no": "...",
  "revision": "...",
  "date": "...",
  "description": "what the document covers, e.g. Ground Floor Block Work Layout",
  "drawings_listed": [{{"drawing_no": "...", "rev": "...", "title": "..."}}],
  "approval_action": "...",
  "consultant_comments": ["..."],
  "issued_by": "...",
  "response_by": "..."
}}
"""


def _cover_page_png(pdf_bytes: bytes) -> str | None:
    """PNG (base64) of page 1 when its embedded text is sparse — submittal
    forms are routinely scanned, leaving client/consultant/contractor/submittal
    number as pixels vision must read. None when the text alone suffices."""
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        if doc.page_count == 0:
            doc.close()
            return None
        page = doc.load_page(0)
        if len(page.get_text().strip()) >= 800:
            doc.close()
            return None
        pix = page.get_pixmap(dpi=150)
        png = base64.b64encode(pix.tobytes("png")).decode("ascii")
        doc.close()
        return png
    except Exception as e:  # noqa: BLE001
        logger.warning("[DOC-PROFILE] cover-page render failed: %s", e)
        return None


async def extract_doc_profile(name: str, extracted_text: str, pdf_bytes: bytes | None = None) -> dict:
    """Return the document-control profile, or {} when nothing is extractable.

    Fail-open: any error returns {} — a missing profile must never fail the
    review.
    """
    text = (extracted_text or "").strip()
    cover_png = _cover_page_png(pdf_bytes) if pdf_bytes else None
    if len(text) < _MIN_TEXT_CHARS and not cover_png:
        return {}
    settings = get_settings()
    llm = ChatOpenAI(
        model=settings.rfi_vision_model,
        temperature=0,
        max_tokens=700,
        api_key=settings.openai_api_key,
    )
    user_text = PROFILE_USER.format(name=name, text=text[:_MAX_TEXT_CHARS])
    if cover_png:
        content: list = [
            {"type": "text", "text": user_text + "\nThe document's first page is also attached as an image — read the form fields from it."},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{cover_png}", "detail": "high"}},
        ]
    else:
        content = user_text
    try:
        resp = await llm.ainvoke([
            SystemMessage(content=PROFILE_SYSTEM),
            HumanMessage(content=content),
        ])
        raw = re.sub(r"^```(?:json)?|```$", "", resp.content.strip(), flags=re.MULTILINE).strip()
        profile = json.loads(raw)
        if not isinstance(profile, dict):
            return {}
        # Drop empty values the model emitted despite the omit rule
        profile = {k: v for k, v in profile.items() if v not in (None, "", [], {})}
        # Comments are rendered as a numbered list downstream — strip any
        # numbering the model copied from the document to avoid "1. 1. ..."
        if isinstance(profile.get("consultant_comments"), list):
            profile["consultant_comments"] = [
                re.sub(r"^\s*\d+\s*[.)-]\s*", "", str(c)).strip()
                for c in profile["consultant_comments"]
                if str(c).strip()
            ]
        logger.info("[DOC-PROFILE] %r → %d field(s): %s", name, len(profile), list(profile.keys()))
        return profile
    except Exception as e:  # noqa: BLE001 — profile is best-effort
        logger.warning("[DOC-PROFILE] extraction failed for %r: %s", name, e)
        return {}
