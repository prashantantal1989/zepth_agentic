"""RFI Review — 9-node linear LangGraph (v1.3)."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time
from typing import Any

import fitz  # PyMuPDF — used for attachment text extraction
import tiktoken
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import StateGraph, END

from backend.config import get_settings
from backend.rfi_review.state import RFIReviewState
from backend.rfi_review.constants import (
    AI_CONTEXT_TOKEN_CAP,
    AI_DRAWING_CAP,
    AGENT_VERSION,
    confidence_label,
)
from backend.rfi_review.prompts import (
    PLANNER_SYSTEM,
    PLANNER_USER,
    DRAFT_SYSTEM,
    DRAFT_USER,
    GAP_PROMPT,
    GAP_CONTEXT_TEMPLATE,
)
from backend.rfi_review import ifc_gate, retrieval_helpers, drawing_reader
from backend.rfi_review import api_helpers as rfi_tools

logger = logging.getLogger(__name__)
_enc = tiktoken.get_encoding("cl100k_base")

_SEP = "=" * 30


def _banner(label: str) -> str:
    return f"\n{_SEP}\n{label}\n{_SEP}"


def _tok(s: str) -> int:
    return len(_enc.encode(s or ""))


# ── Helper: GPT-4o vision OCR for scanned PDFs ───────────────────────────
async def _ocr_with_vision(pdf_bytes: bytes, name: str, n_pages: int) -> str:
    """Extract text from a scanned (image-only) PDF using GPT-4o vision."""
    settings = get_settings()
    llm = ChatOpenAI(
        model=settings.rfi_vision_model,
        max_tokens=2000,
        api_key=settings.openai_api_key,
    )
    pdf_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    pages_text = []
    for i in range(min(n_pages, 6)):  # cap at 6 pages to limit cost
        pix = pdf_doc[i].get_pixmap(dpi=150)
        img_bytes = pix.tobytes("png")
        img_b64 = base64.b64encode(img_bytes).decode()
        msg = HumanMessage(content=[
            {"type": "text", "text": "Extract all visible text from this document page verbatim. Return only the text content, no commentary."},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_b64}", "detail": "high"}},
        ])
        try:
            resp = await llm.ainvoke([msg])
            pages_text.append(resp.content or "")
        except Exception as e:
            logger.warning("[RFI-REVIEW] Vision OCR page %d failed for %s: %s", i, name, e)
    pdf_doc.close()
    return "\n".join(pages_text)


# ── Helper: extract text from a downloaded PDF ───────────────────────────
async def _extract_text_from_doc(doc_meta: dict, auth, project_id: int,
                                 source: str = "doc_register") -> dict | None:
    """Download a PDF and return {name, extracted_text} using PyMuPDF.

    Tries two download strategies:
    1. doc_reg_id / dc_documents_id → download via document-register/downloadDocDetails API
    2. doc_url → download from CDN (path depends on source)
       - source="rfi": CDN path = rfi/docs/{doc_url}
       - source="doc_register": CDN path = doc_mgmt/{project_id}/docs/{doc_url}
       - source="spec": CDN path = doc_mgmt/{project_id}/docs/{doc_url}
    """
    import requests as _req
    from backend.config import get_settings

    # Resolve doc register ID — different field names per API
    doc_reg_id = (
        doc_meta.get("doc_reg_id")
        or doc_meta.get("dc_documents_id")
        or doc_meta.get("document_id")
    )
    doc_url = doc_meta.get("doc_url")
    name = (
        doc_meta.get("doc_name")
        or doc_meta.get("document_name")
        or doc_meta.get("doc_number")
        or doc_meta.get("document_number")
        or doc_meta.get("title")
        or str(doc_meta.get("id", "unknown"))
    )
    ext = (doc_meta.get("file_extension") or doc_meta.get("doc_extension") or "").lower()
    if not ext:
        file_name = doc_meta.get("file_name") or doc_meta.get("doc_name") or ""
        ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""

    logger.info(
        "[DOC-EXTRACT] ── source=%s name=%r ext=%r doc_reg_id=%s doc_url=%s",
        source, name, ext or "(none)", doc_reg_id, doc_url or "(none)",
    )

    # Skip non-PDF files
    if ext and ext not in ("pdf",):
        logger.warning("[DOC-EXTRACT] SKIP non-PDF: %s (ext=%s) — only PDF supported", name, ext)
        return None

    if not doc_reg_id and not doc_url:
        logger.warning("[DOC-EXTRACT] SKIP %s — no doc_reg_id and no doc_url, cannot download. meta keys: %s", name, list(doc_meta.keys()))
        return None

    pdf_bytes = None

    # Strategy 1: Download via doc register API (if we have a doc_reg_id)
    if doc_reg_id:
        logger.info("[DOC-EXTRACT] Strategy 1: doc register API — document_id=%s", doc_reg_id)
        try:
            pdf_bytes = await asyncio.to_thread(
                rfi_tools.download_doc_details,
                project_id=project_id,
                document_id=int(doc_reg_id),
                auth=auth,
            )
            if pdf_bytes:
                logger.info("[DOC-EXTRACT] Strategy 1 SUCCESS: %d bytes downloaded for %s", len(pdf_bytes), name)
            else:
                logger.warning("[DOC-EXTRACT] Strategy 1 FAILED: doc register API returned empty/None for %s (id=%s)", name, doc_reg_id)
        except Exception as e:
            logger.warning("[DOC-EXTRACT] Strategy 1 ERROR for %s (id=%s): %s", name, doc_reg_id, e)

    # Strategy 1.5: look up doc via filter_docs to find its CDN path
    if not pdf_bytes and doc_reg_id:
        logger.info("[DOC-EXTRACT] Strategy 1.5: filter_docs lookup — doc_id=%s", doc_reg_id)
        try:
            all_docs_resp = await asyncio.to_thread(rfi_tools.filter_docs, project_id=project_id, auth=auth)
            doc_list = (all_docs_resp.get("data") or []) if isinstance(all_docs_resp, dict) else []
            matched = next(
                (d for d in doc_list if (d.get("id") or d.get("document_id")) == int(doc_reg_id)), None
            )
            if matched:
                fallback_url = (
                    matched.get("file_path") or matched.get("doc_url") or matched.get("download_url")
                )
                if fallback_url:
                    if not fallback_url.startswith("http"):
                        cdn = get_settings().zepth_cdn_url.rstrip("/")
                        fallback_url = f"{cdn}/doc_mgmt/{project_id}/docs/{fallback_url.lstrip('/')}"
                    logger.info("[DOC-EXTRACT] Strategy 1.5: url=%s", fallback_url)
                    resp15 = await asyncio.to_thread(lambda u=fallback_url: _req.get(u, timeout=60))
                    if resp15.status_code == 200 and len(resp15.content) > 100:
                        pdf_bytes = resp15.content
                        logger.info("[DOC-EXTRACT] Strategy 1.5 SUCCESS: %d bytes for %s", len(pdf_bytes), name)
                    else:
                        logger.warning(
                            "[DOC-EXTRACT] Strategy 1.5 FAILED: HTTP %d, %d bytes — url=%s",
                            resp15.status_code, len(resp15.content), fallback_url,
                        )
                else:
                    logger.warning("[DOC-EXTRACT] Strategy 1.5: doc_id=%s found in filter_docs but no file_path/doc_url", doc_reg_id)
            else:
                logger.warning("[DOC-EXTRACT] Strategy 1.5: doc_id=%s not found in filter_docs (%d docs)", doc_reg_id, len(doc_list))
        except Exception as _exc15:
            logger.warning("[DOC-EXTRACT] Strategy 1.5 ERROR for %s (id=%s): %s", name, doc_reg_id, _exc15)

    # Strategy 2: Download from CDN via doc_url
    if not pdf_bytes and doc_url:
        cdn_base = get_settings().zepth_cdn_url.rstrip("/")
        if doc_url.startswith("http://") or doc_url.startswith("https://"):
            url = doc_url  # already a full URL — use directly
        elif source == "rfi":
            url = f"{cdn_base}/rfi/docs/{doc_url}"
        else:
            url = f"{cdn_base}/doc_mgmt/{project_id}/docs/{doc_url}"
        logger.info("[DOC-EXTRACT] Strategy 2: CDN download — url=%s", url)
        try:
            resp = await asyncio.to_thread(lambda u=url: _req.get(u, timeout=60))
            if resp.status_code == 200 and len(resp.content) > 100:
                pdf_bytes = resp.content
                logger.info("[DOC-EXTRACT] Strategy 2 SUCCESS: %d bytes from CDN for %s", len(pdf_bytes), name)
            else:
                logger.warning(
                    "[DOC-EXTRACT] Strategy 2 FAILED: HTTP %d, %d bytes — url=%s",
                    resp.status_code, len(resp.content), url,
                )
        except Exception as e:
            logger.warning("[DOC-EXTRACT] Strategy 2 ERROR for %s: %s (url=%s)", name, e, url)

    if not pdf_bytes:
        logger.error(
            "[DOC-EXTRACT] DOWNLOAD FAILED for %s — both strategies exhausted. "
            "doc_reg_id=%s doc_url=%s source=%s project_id=%s",
            name, doc_reg_id, doc_url, source, project_id,
        )
        return None

    try:
        pdf_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        n_pages = pdf_doc.page_count
        text = "\n".join(pdf_doc[i].get_text().strip() for i in range(n_pages))
        # Large-format pages (≥ A3) mean this is a drawing set, not a text
        # document — flag it so Node 1 can run the vision drawing analysis.
        is_drawing = any(
            max(pdf_doc[i].rect.width, pdf_doc[i].rect.height) >= drawing_reader.DRAWING_MIN_PAGE_PT
            for i in range(n_pages)
        )
        pdf_doc.close()
        logger.info("[DOC-EXTRACT] PyMuPDF extracted %d chars from %d pages of %s (is_drawing=%s)",
                    len(text), n_pages, name, is_drawing)
    except Exception as e:
        logger.warning("[DOC-EXTRACT] PyMuPDF FAILED for %s: %s", name, e)
        return None

    # Fallback: scanned PDFs return near-zero text — use GPT-4o vision OCR
    avg_chars = len(text) / max(n_pages, 1)
    if avg_chars < 100:
        logger.info(
            "[DOC-EXTRACT] SCANNED PDF detected: %d chars / %d pages (avg=%.0f < 100) — "
            "triggering GPT-4o vision OCR for %s",
            len(text), n_pages, avg_chars, name,
        )
        try:
            text = await _ocr_with_vision(pdf_bytes, name, n_pages)
            logger.info("[DOC-EXTRACT] Vision OCR SUCCESS: extracted %d chars from %s", len(text), name)
        except Exception as e:
            logger.warning("[DOC-EXTRACT] Vision OCR FAILED for %s: %s", name, e)
    else:
        logger.info("[DOC-EXTRACT] Text quality OK: avg %.0f chars/page for %s", avg_chars, name)

    logger.info("[DOC-EXTRACT] ── DONE %s: total %d chars, %d pages ──", name, len(text), n_pages)
    result: dict = {"name": name, "extracted_text": text, "pages": n_pages, "chars": len(text)}
    if is_drawing:
        result["is_drawing"] = True
        result["pdf_bytes"] = pdf_bytes  # kept for vision analysis, stripped before state
    return result


# ── Node 1 ─────────────────────────────────────────────────────────────────
async def load_rfi(state: RFIReviewState) -> dict:
    auth = state["auth"]
    pid = state["project_id"]
    rfi_id = state["rfi_id"]

    logger.info(_banner(f"Node 1 ── load_rfi  |  rfi_id={rfi_id}  project_id={pid}"))

    # Mark AI review status as "processing" immediately
    try:
        await asyncio.to_thread(
            rfi_tools.update_ai_review_status,
            rfi_id=rfi_id, project_id=pid, auth=auth, status="processing",
        )
        logger.info("[RFI-REVIEW] Updated AI review status to 'processing'")
    except Exception as e:
        logger.warning("[RFI-REVIEW] updateAiReviewStatus(processing) failed: %s", e)

    detail = await asyncio.to_thread(
        rfi_tools.get_rfi_detail, project_id=pid, rfi_id=rfi_id, auth=auth
    )
    q_docs = await asyncio.to_thread(
        rfi_tools.get_rfi_question_docs, project_id=pid, rfi_id=rfi_id, auth=auth
    )
    # Normalize the details response. Legacy PHP returns a dict with a
    # form_fields wrapper; Zepth Core returns a flat row (sometimes as [row]).
    if isinstance(detail, list):
        detail = detail[0] if detail and isinstance(detail[0], dict) else {}
    data = detail if isinstance(detail, dict) else {}
    form = data.get("form_fields") or {}
    form.setdefault("attachments", q_docs if isinstance(q_docs, list) else [])

    # Extract dc_discipline (numeric element_value ID) from the details response.
    # It may be at the top level of data or inside a nested rfi_list entry.
    rfi_list = data.get("rfi_list")
    rfi_list_first = (rfi_list[0] if isinstance(rfi_list, list) and rfi_list else {})
    dc_discipline = (
        data.get("dc_discipline")
        or rfi_list_first.get("dc_discipline")
    )
    if dc_discipline:
        try:
            form["dc_discipline"] = int(dc_discipline)
        except (ValueError, TypeError):
            pass

    # Merge trigger form fields (from React Add RFI page) — non-empty values
    # override the details API; a server-side review_started ping sends none.
    trigger_ff = state.get("trigger_form_fields", {})
    for key in ("rfi_type", "floors_selected", "discipline", "spec_section", "drawing_refs", "ai_ref_doc_ids"):
        if trigger_ff.get(key):
            form[key] = trigger_ff[key]

    # Core-native fallback: fill remaining gaps from the flat details row so a
    # form-less trigger (server ping, manual button) loads the same context the
    # create page used to send.
    _flat_aliases = {
        "rfi_type": ("rfi_type",),
        "floors_selected": ("floors_selected",),
        "discipline": ("discipline", "discipline_id"),
        "spec_section": ("spec_section", "specification_section"),
        "drawing_refs": ("drawing_refs", "drawing_reference"),
        "selected_rag_agents": ("selected_rag_agents",),
        "ai_ref_doc_ids": ("ai_ref_doc_ids",),
    }
    for form_key, detail_keys in _flat_aliases.items():
        if form.get(form_key):
            continue
        for dk in detail_keys:
            val = data.get(dk)
            if isinstance(val, str) and val.strip().startswith(("[", "{")):
                try:
                    val = json.loads(val)
                except (ValueError, TypeError):
                    pass
            if val:
                form[form_key] = val
                break

    logger.info(
        "[RFI-REVIEW] RFI loaded: title=\"%s\" rfi_type=%s discipline=%s dc_discipline=%s",
        data.get("title", "")[:80], form.get("rfi_type", ""), form.get("discipline", ""),
        form.get("dc_discipline"),
    )
    logger.info(
        "[RFI-REVIEW] floors_selected=%s drawing_refs=%s spec_section=%s",
        form.get("floors_selected", []), form.get("drawing_refs", ""), form.get("spec_section", ""),
    )
    logger.info(
        "[RFI-REVIEW] Question docs: %d attachments found",
        len(form.get("attachments", [])),
    )
    logger.info(
        "[RFI-REVIEW] Selected RAG agents: %s",
        state.get("selected_rag_agents", []),
    )

    # RFI attachments (main docs from getQuestionDocs) — source="rfi" → CDN: rfi/docs/{doc_url}
    # Note: get-ai-review-docs (admin-selected specs) is skipped — review uses IFC transmittal docs only
    q_list = q_docs if isinstance(q_docs, list) else []
    logger.info("[N1] ── Doc source field audit ──")
    if q_list:
        logger.info("[N1] q_docs(rfi-attachment)[0] keys: %s  sample: doc_reg_id=%s dc_documents_id=%s doc_url=%s",
                    list(q_list[0].keys()),
                    q_list[0].get("doc_reg_id"), q_list[0].get("dc_documents_id"),
                    str(q_list[0].get("doc_url", ""))[:60])
    else:
        logger.info("[N1] q_docs(rfi-attachment): EMPTY (0 items)")

    logger.info("[N1] Queuing %d RFI attachment(s) for download (source=rfi):", len(q_list))
    for i, d in enumerate(q_list):
        logger.info("[N1]   att[%d] name=%r dc_documents_id=%s doc_url=%s ext=%s",
                    i, d.get("doc_name") or d.get("document_name"),
                    d.get("dc_documents_id"), str(d.get("doc_url", ""))[:60],
                    d.get("file_extension") or d.get("doc_extension"))
    attachment_tasks = [
        _extract_text_from_doc(d, auth, pid, source="rfi")
        for d in q_list
    ]

    # Run downloads in parallel
    logger.info("[N1] Starting parallel download of %d doc(s)...", len(attachment_tasks))
    all_results = await asyncio.gather(*attachment_tasks, return_exceptions=True)
    for i, r in enumerate(all_results):
        if isinstance(r, Exception):
            logger.error("[N1] Doc extraction task[%d] raised exception: %s", i, r)
        elif r is None:
            logger.warning("[N1] Doc extraction task[%d] returned None (download or parse failed)", i)
        else:
            logger.info("[N1] Doc extraction task[%d] OK: name=%r chars=%d", i, r.get("name"), len(r.get("extracted_text", "")))

    attachment_texts = [r for r in all_results if isinstance(r, dict)]

    # Fetch AI reference documents (registry docs passed from the create form)
    ai_ref_doc_ids = form.get("ai_ref_doc_ids") or []
    if ai_ref_doc_ids:
        logger.info("[N1] Queuing %d AI ref doc(s) for download (source=doc_register):", len(ai_ref_doc_ids))
        ref_tasks = [
            _extract_text_from_doc(
                {"dc_documents_id": int(did), "doc_name": str(did)},
                auth, pid, source="doc_register",
            )
            for did in ai_ref_doc_ids
        ]
        ref_results = await asyncio.gather(*ref_tasks, return_exceptions=True)
        for i, r in enumerate(ref_results):
            if isinstance(r, Exception):
                logger.error("[N1] AI ref doc task[%d] exception: %s", i, r)
            elif r is None:
                logger.warning("[N1] AI ref doc task[%d] returned None", i)
            else:
                logger.info("[N1] AI ref doc task[%d] OK: name=%r chars=%d", i, r.get("name"), len(r.get("extracted_text", "")))
        ai_ref_doc_texts = [r for r in ref_results if isinstance(r, dict)]
    else:
        ai_ref_doc_texts = []

    logger.info(
        "[N1] RESULT: %d/%d RFI attachment(s) extracted, %d/%d AI ref doc(s) extracted",
        len(attachment_texts), len(q_list), len(ai_ref_doc_texts), len(ai_ref_doc_ids),
    )

    # ── Document Register scan — ONLY when the RFI arrived with no documents.
    # Matches the whole register catalog by metadata, confirms candidates with
    # one judge call, deep-reads at most rfi_scan_deep_read_max. Scan texts
    # merge into attachment_texts BEFORE the vision block below, so drawing-like
    # register finds get the full vision treatment like uploaded attachments.
    register_scan_meta: dict = {"verdict": "skipped_has_attachments"}
    if not attachment_texts and not ai_ref_doc_texts and get_settings().rfi_scan_enabled:
        try:
            from backend.rfi_review.register_scan import scan_register
            question_text = f"{data.get('title', '')}\n" + re.sub(r"<[^>]+>", " ", data.get("description", "") or "")
            scan = await scan_register(
                question=question_text, project_id=pid, auth=auth,
                rfi_title=data.get("title", ""), rfi_description=data.get("description", "") or "",
            )
            register_scan_meta = scan["meta"]
            attachment_texts.extend(scan["texts"])
        except Exception as e:  # noqa: BLE001 — the scan must never fail the review
            logger.warning("[N1] Register scan failed (review continues): %s", e)
            register_scan_meta = {"verdict": "scan_failed"}

    # Vision drawing analysis for uploaded drawing-like attachments — the same
    # treatment IFC register drawings get, so an uploaded drawing is actually
    # REVIEWED (title block, levels, findings vs the question), not just OCR'd.
    attachment_drawing_analyses: list = []
    drawing_atts = [r for r in attachment_texts if r.get("is_drawing") and r.get("pdf_bytes")]
    if drawing_atts:
        logger.info("[N1] %d uploaded attachment(s) look like drawings — running vision analysis", len(drawing_atts))
        dwg_tasks = [
            drawing_reader.read_drawing_from_bytes(
                pdf_bytes=r["pdf_bytes"],
                name=r.get("name", ""),
                rfi_title=data.get("title", ""),
                rfi_description=data.get("description", "") or "",
            )
            for r in drawing_atts
        ]
        dwg_results = await asyncio.gather(*dwg_tasks, return_exceptions=True)
        for src_doc, r in zip(drawing_atts, dwg_results):
            if isinstance(r, Exception):
                logger.warning("[N1] Uploaded-drawing analysis task failed: %s", r)
            elif isinstance(r, list):
                # Register-scan finds are SEARCHED, not uploaded — label their
                # sheets honestly or the review claims an upload that never happened
                if src_doc.get("source") == "register_scan":
                    for sheet in r:
                        sheet["transmittal_ref"] = "Document Register (AI scan)"
                        sheet["source"] = "register_scan"
                src_doc["sheet_details"] = [
                    {
                        "doc_number": s.get("doc_number", ""),
                        "drawing_type": s.get("drawing_type", ""),
                        "area_covered": s.get("area_covered", ""),
                        "summary": (s.get("vision") or {}).get("sheet_summary", ""),
                        "inventory": [
                            str(x) for x in ((s.get("vision") or {}).get("sheet_inventory") or [])
                            if isinstance(x, (str, int, float))
                        ][:14],
                        # Zero counts are the model echoing the example keys, not
                        # a real count of nothing — keep positive numbers only
                        "counts": {
                            k: v
                            for k, v in (((s.get("vision") or {}).get("notable_counts") or {}).items())
                            if isinstance(v, (int, float)) and v > 0
                        },
                    }
                    for s in r
                ]
                attachment_drawing_analyses.extend(r)
        logger.info("[N1] Uploaded-drawing analyses: %d sheet(s) analyzed", len(attachment_drawing_analyses))

    # Document-control profiles — the A4 cover/submittal page is invisible to
    # the vision reader (drawing-sized pages only), so its facts (client,
    # consultant, contractor, submittal no, approval action, consultant
    # comments) are extracted here from the text of every read document.
    profile_docs = [
        r for r in attachment_texts + ai_ref_doc_texts
        if len(r.get("extracted_text") or "") >= 200 or r.get("pdf_bytes")
    ]
    if profile_docs:
        from backend.rfi_review.doc_profile import extract_doc_profile
        prof_results = await asyncio.gather(
            *(
                extract_doc_profile(
                    r.get("name", ""), r.get("extracted_text", ""), pdf_bytes=r.get("pdf_bytes")
                )
                for r in profile_docs
            ),
            return_exceptions=True,
        )
        for r, p in zip(profile_docs, prof_results):
            if isinstance(p, dict) and p:
                r["doc_profile"] = p
        logger.info(
            "[N1] Doc profiles: %d/%d document(s) profiled",
            sum(1 for r in profile_docs if r.get("doc_profile")), len(profile_docs),
        )
    # PDF bytes were only needed for vision — never carry them in graph state
    for r in attachment_texts:
        r.pop("pdf_bytes", None)
    for r in ai_ref_doc_texts:
        r.pop("pdf_bytes", None)

    logger.info(_banner("Node 1 ── load_rfi  COMPLETE"))

    out = {
        "rfi_data": data,
        "form_fields": form,
        "attachment_texts": attachment_texts,
        "ai_ref_doc_texts": ai_ref_doc_texts,
        "attachment_drawing_analyses": attachment_drawing_analyses,
        "register_scan": register_scan_meta,
        "_start_time": time.time(),
    }
    # A server ping carries no RAG-agent selection — recover the create-time
    # choice persisted on the rfi row (rfis.selected_rag_agents).
    if not state.get("selected_rag_agents") and isinstance(form.get("selected_rag_agents"), list):
        out["selected_rag_agents"] = form["selected_rag_agents"]
    return out


# ── Node 2 ─────────────────────────────────────────────────────────────────
_REV_RE = re.compile(
    r"\bR0?[1-9]\b|revision\s+\d+|previous\s+ref|continues?\s+of\s+RFI",
    re.IGNORECASE,
)


async def detect_revision(state: RFIReviewState) -> dict:
    logger.info(_banner("Node 2 ── detect_revision"))
    data = state.get("rfi_data", {})
    text = f"{data.get('title','')} {data.get('description','')}"
    m = _REV_RE.search(text)
    if not m:
        result = {"is_revision": False, "prior_rfi_id": None}
        logger.info("[N2] No revision keywords found — is_revision=False")
    else:
        prior = data.get("previous_rfi_id") or data.get("prior_rfi_id")
        result = {"is_revision": True, "prior_rfi_id": prior}
        logger.info("[N2] Revision keyword matched: %r — is_revision=True prior_rfi_id=%s", m.group(), prior)
    logger.info(_banner("Node 2 ── detect_revision  COMPLETE"))
    return result


# ── Node 3 ─────────────────────────────────────────────────────────────────
async def duplicate_check(state: RFIReviewState) -> dict:
    logger.info(_banner("Node 3 ── duplicate_check"))
    if state.get("is_revision"):
        logger.info("[N3] Skipping duplicate check — RFI is a revision")
        logger.info(_banner("Node 3 ── duplicate_check  COMPLETE"))
        return {"duplicate_match": None}

    settings = get_settings()
    data = state.get("rfi_data", {})
    query = f"{data.get('title', '')}\n{(data.get('description') or '')[:2000]}".strip()
    if not query:
        logger.info("[N3] No title/description to search with")
        logger.info(_banner("Node 3 ── duplicate_check  COMPLETE"))
        return {"duplicate_match": None}

    # Closed-RFI memory search — same project only, commercial overrides
    # excluded, fail-open (Qdrant down → empty results, review continues).
    from backend.rfi_memory import store as rfi_memory_store

    hits = await asyncio.to_thread(
        rfi_memory_store.search_closed_rfis,
        project_id=state["project_id"],
        query_text=query,
        limit=5,
        exclude_rfi_id=state["rfi_id"],
    )
    dup = next((h for h in hits if h["score"] >= settings.rfi_dup_threshold), None)
    related = [
        h for h in hits
        if settings.rfi_related_threshold <= h["score"] < settings.rfi_dup_threshold
    ]
    precedents = [h for h in hits if h["score"] >= settings.rfi_related_threshold][:3]

    if dup:
        logger.info("[N3] DUPLICATE: %s (score %.3f) — signed answer available",
                    dup.get("rfi_number") or dup.get("rfi_id"), dup["score"])
    logger.info("[N3] memory search: %d hit(s), duplicate=%s, related=%d, precedents=%d",
                len(hits), bool(dup), len(related), len(precedents))
    logger.info(_banner("Node 3 ── duplicate_check  COMPLETE"))
    return {
        "duplicate_match": dup or None,
        "related_rfis": related,
        "precedent_rfis": precedents,
    }


# ── Node 4 ─────────────────────────────────────────────────────────────────
async def retrieval_planner(state: RFIReviewState) -> dict:
    settings = get_settings()
    form = state.get("form_fields", {})
    data = state.get("rfi_data", {})

    logger.info(_banner(f"Node 4 ── retrieval_planner  |  model={settings.rfi_planner_model}"))
    logger.info("[N4] Input: rfi_type=%r discipline=%r floors=%s drawing_refs=%s spec_section=%r",
                form.get("rfi_type"), form.get("discipline"), form.get("floors_selected"),
                form.get("drawing_refs"), form.get("spec_section"))

    planner = ChatOpenAI(
        model=settings.rfi_planner_model,
        temperature=0,
        max_tokens=300,
        api_key=settings.openai_api_key,
    )
    planner_user = PLANNER_USER.format(
        rfi_type=form.get("rfi_type", ""),
        title=data.get("title", ""),
        description=(data.get("description", "") or "")[:500],
        discipline=form.get("discipline", ""),
        second_discipline=form.get("second_discipline", "") or "not specified",
        drawing_refs=form.get("drawing_refs", []) or "none",
        spec_section=form.get("spec_section", "") or "none",
        proposed_solution_present=bool(form.get("proposed_solution")),
        floors_selected=form.get("floors_selected", []),
    )
    try:
        resp = await planner.ainvoke([
            SystemMessage(content=PLANNER_SYSTEM),
            HumanMessage(content=planner_user),
        ])
        raw = resp.content.strip()
        logger.info("[N4] Planner raw response: %s", raw[:500])
        raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.MULTILINE).strip()
        plan = json.loads(raw)
    except Exception as e:
        logger.warning("[N4] Planner JSON parse FAILED: %s — using fallback plan", e)
        plan = {
            "fetch_drawings": [{"discipline": form.get("discipline", ""), "floors": form.get("floors_selected", [])}],
            "fetch_spec": None,
            "fetch_code": [],
            "fetch_materials": False,
            "needs_doc_register_search": False,
            "proposed_solution_present": False,
            "floor_required": False,
            "planner_reasoning": "fallback minimal plan (planner parse failed)",
        }

    logger.info(
        "[N4] Planner result: fetch_drawings=%s fetch_spec=%s fetch_code=%s "
        "fetch_materials=%s needs_doc_register_search=%s floor_required=%s",
        plan.get("fetch_drawings"), plan.get("fetch_spec"), plan.get("fetch_code"),
        plan.get("fetch_materials"), plan.get("needs_doc_register_search"), plan.get("floor_required"),
    )
    logger.info("[N4] Planner reasoning: \"%s\"", plan.get("planner_reasoning", ""))

    # ── Post-planner safety fallbacks ────────────────────────────────────────
    # 1. Clash/Discrepancy with floors but planner returned no drawings — force retrieval
    if (form.get("rfi_type") == "clash_discrepancy"
            and form.get("floors_selected")
            and not plan.get("fetch_drawings")):
        disc = form.get("discipline") or ""
        plan["fetch_drawings"] = [{"discipline": disc, "floors": form.get("floors_selected", [])}]
        logger.info("[N4-FALLBACK] clash_discrepancy override: fetch_drawings set to %s", plan["fetch_drawings"])

    # 2. User selected RAG agents but planner skipped spec — force spec retrieval
    selected_agents = state.get("selected_rag_agents") or []
    if selected_agents and not plan.get("fetch_spec"):
        plan["fetch_spec"] = {
            "discipline": form.get("discipline") or "",
            "section": form.get("spec_section") or "",
        }
        logger.info("[N4-FALLBACK] selected_rag_agents override: fetch_spec forced to %s", plan["fetch_spec"])

    logger.info(_banner("Node 4 ── retrieval_planner  COMPLETE"))

    return {
        "retrieval_plan": plan,
        "floor_required": bool(plan.get("floor_required")),
    }


# ── Node 5 ─────────────────────────────────────────────────────────────────
async def validate_plan(state: RFIReviewState) -> dict:
    floors = state.get("form_fields", {}).get("floors_selected", [])
    logger.info(_banner(f"Node 5 ── validate_plan  |  floor_required={state.get('floor_required')}  floors={floors}"))
    if state.get("floor_required") and not floors:
        uploaded = state.get("attachment_drawing_analyses") or []
        if uploaded:
            # No floors to drive register retrieval, but the contractor uploaded
            # the drawing(s) — review proceeds on the uploaded sheets.
            logger.info("[N5] floor_required with no floors, but %d uploaded drawing sheet(s) analyzed — proceeding", len(uploaded))
            logger.info(_banner("Node 5 ── validate_plan  COMPLETE"))
            return {"floor_required": False}
        logger.warning("[N5] EARLY STOP: Clash/Discrepancy RFI with no floors selected — cannot retrieve drawings")
        logger.info(_banner("Node 5 ── validate_plan  EARLY STOP"))
        return {
            "flags": ["floor_required"],
            "confidence_score": 0.0,
            "draft_response": (
                "This clash/discrepancy RFI does not specify a floor, so the relevant "
                "drawing set could not be retrieved for review. Please add the floor(s) "
                "to the RFI — or return it to the contractor to specify them — and "
                "re-run the AI review."
            ),
            "_early_stop": True,
        }
    if state.get("floor_required") and floors:
        logger.info("[N5] floor_required=True but floors=%s exist — overriding to floor_required=False, continuing", floors)
        logger.info(_banner("Node 5 ── validate_plan  COMPLETE"))
        return {"floor_required": False}
    logger.info("[N5] Plan valid — proceeding to retrieval")
    logger.info(_banner("Node 5 ── validate_plan  COMPLETE"))
    return {}


# ── Node 6 ─────────────────────────────────────────────────────────────────
async def execute_retrieval(state: RFIReviewState) -> dict:
    if state.get("_early_stop"):
        logger.info("[N6] Skipping — _early_stop=True")
        return {}

    logger.info(_banner("Node 6 ── execute_retrieval"))

    plan = state.get("retrieval_plan", {})
    auth = state["auth"]
    pid = state["project_id"]
    form = state.get("form_fields", {})
    data = state.get("rfi_data", {})

    # Build IFC gate (contractor id best-effort)
    contractor_id = form.get("contractor_id") or data.get("contractor_id") or 0
    logger.info("[N6] Building IFC gate: project_id=%s contractor_id=%s", pid, contractor_id)
    try:
        ifc_docs = await ifc_gate.build_ifc_docs(auth, pid, contractor_id)
    except Exception as e:
        logger.error("[N6] IFC gate FAILED: %s", e)
        ifc_docs = {}

    if ifc_docs:
        sample_ids = list(ifc_docs.keys())[:5]
        logger.info("[N6] IFC Gate: %d docs in whitelist. Sample doc_ids: %s", len(ifc_docs), sample_ids)
    else:
        logger.warning("[N6] IFC Gate: 0 docs in whitelist — ALL drawings will be SKIPPED (IFC gate blocks them). "
                       "Check getTransmittalByTab params and whether Published transmittals exist for this project.")

    # Prefer dc_discipline (numeric ID from details API) for filterDocs — more reliable than name lookup.
    # Keep string label separately for logs and RAG prompts.
    disc_label = form.get("discipline", "")
    dc_disc = form.get("dc_discipline")
    disc = str(dc_disc) if dc_disc else disc_label  # passed to drawing_reader → get_discipline_filter
    floors = form.get("floors_selected", [])
    refs = form.get("drawing_refs", "")
    logger.info("[N6] Drawing search params: discipline=%r (dc_discipline=%s) floors=%s refs=%s",
                disc_label, dc_disc, floors, refs)

    drawing_tasks = []
    drawing_items = plan.get("fetch_drawings") or []
    if drawing_items:
        refs_list = refs if isinstance(refs, list) else [refs] if refs else []
        logger.info("[N6] Drawing tasks: %d discipline/floor group(s) to fetch", len(drawing_items))
        for item in drawing_items:
            item_disc = item.get("discipline", disc) if isinstance(item, dict) else disc
            item_floors = item.get("floors", floors) if isinstance(item, dict) else floors
            logger.info("[N6]   Drawing task: discipline=%r floors=%s refs=%s", item_disc, item_floors, refs_list)
            drawing_tasks.append(
                drawing_reader.fetch_and_read_drawings(
                    auth=auth,
                    project_id=pid,
                    user_id=state["user_id"],
                    discipline=item_disc,
                    floors=item_floors,
                    drawing_refs=refs_list,
                    rfi_title=data.get("title", ""),
                    rfi_description=data.get("description", ""),
                    ifc_docs=ifc_docs,
                )
            )
    else:
        logger.info("[N6] No drawing tasks (fetch_drawings=[]) — planner did not request drawings")

    # Spec RAG — pass selected_rag_agents from trigger
    selected_agents = state.get("selected_rag_agents", [])
    fetch_spec = plan.get("fetch_spec")
    if fetch_spec:
        spec_disc = fetch_spec.get("discipline", form.get("discipline", "")) if isinstance(fetch_spec, dict) else form.get("discipline", "")
        spec_sec = fetch_spec.get("section", form.get("spec_section", "")) if isinstance(fetch_spec, dict) else form.get("spec_section", "")
        logger.info("[N6] Spec RAG: discipline=%r section=%r collections=%s", spec_disc, spec_sec, selected_agents or ["auto-detect"])
        spec_task = retrieval_helpers.call_spec_rag(
            spec_disc, spec_sec,
            data.get("title", ""),
            data.get("description", ""),
            selected_rag_agents=selected_agents,
            rfi_type=form.get("rfi_type", ""),
        )
    else:
        logger.info("[N6] Spec RAG: SKIPPED (planner did not request fetch_spec)")
        spec_task = asyncio.sleep(0, result=[])

    fetch_code = plan.get("fetch_code") or []
    if fetch_code:
        logger.info("[N6] Code/compliance RAG: codes=%s", fetch_code)
    else:
        logger.info("[N6] Code/compliance RAG: SKIPPED")
    code_task = retrieval_helpers.call_compliance_rag(
        fetch_code,
        data.get("title", ""),
        data.get("description", ""),
    )
    mat_task = (
        retrieval_helpers.lookup_materials_schedule(pid)
        if plan.get("fetch_materials")
        else asyncio.sleep(0, result={})
    )
    if plan.get("fetch_materials"):
        logger.info("[N6] Materials schedule: FETCHING for project_id=%s", pid)
    else:
        logger.info("[N6] Materials schedule: SKIPPED")

    if plan.get("needs_doc_register_search"):
        logger.info("[N6] Doc register search: discipline=%r query=%r", form.get("discipline", ""), data.get("title", ""))
        dr_task = retrieval_helpers.search_doc_register(
            auth, pid, form.get("discipline", ""), data.get("title", ""), ifc_docs
        )
    else:
        logger.info("[N6] Doc register search: SKIPPED (planner did not set needs_doc_register_search)")
        dr_task = asyncio.sleep(0, result={})

    all_tasks = [*drawing_tasks, spec_task, code_task, mat_task, dr_task]
    results = await asyncio.gather(*all_tasks, return_exceptions=True)

    # Unpack: first N results are drawing tasks, rest are spec/code/mat/dr
    n_dwg_tasks = len(drawing_tasks)
    dwg_results = results[:n_dwg_tasks]
    spec_chunks, code_chunks, mat_data, dr_data = results[n_dwg_tasks:]

    # Merge all drawing task results into single lists
    drawings, skipped = [], []
    for dwg_result in dwg_results:
        if isinstance(dwg_result, Exception):
            logger.warning("[RFI-REVIEW] Drawing task exception: %s", dwg_result)
            continue
        if isinstance(dwg_result, tuple):
            d, s = dwg_result
            drawings.extend(d)
            skipped.extend(s)
    flags = list(state.get("flags", []) or [])
    if isinstance(spec_chunks, Exception):
        logger.error("[N6] Spec RAG EXCEPTION: %s", spec_chunks)
        flags.append("spec_retrieval_failed")
        spec_chunks = []
    if isinstance(code_chunks, Exception):
        logger.error("[N6] Code RAG EXCEPTION: %s", code_chunks)
        flags.append("code_retrieval_failed")
        code_chunks = []
    if isinstance(mat_data, Exception):
        logger.warning("[N6] Materials schedule EXCEPTION: %s", mat_data)
        mat_data = {}
    if isinstance(dr_data, Exception):
        logger.warning("[N6] Doc register search EXCEPTION: %s", dr_data)
        dr_data = {}
    uploaded_dwgs = state.get("attachment_drawing_analyses", []) or []
    if not drawings and drawing_items:
        if uploaded_dwgs:
            # Register retrieval came up empty, but the review has the uploaded
            # sheets — that's a normal run, not a warning.
            logger.info("[N6] 0 register drawings passed the IFC gate — review proceeds on %d uploaded sheet(s)", len(uploaded_dwgs))
        else:
            flags.append("no_ifc_drawings_found")
            logger.warning("[N6] no_ifc_drawings_found — %d drawing task(s) ran but 0 drawings passed the IFC gate", len(drawing_items))

    logger.info("[N6] ── Retrieval results ──")
    logger.info("[N6]   Drawings: %d fetched, %d skipped (cap=%d)", len(drawings), len(skipped), AI_DRAWING_CAP)
    if skipped:
        logger.info("[N6]   Skipped drawing refs: %s", [s.get("doc_number") for s in skipped[:5]])
    logger.info("[N6]   Spec RAG: %d chunk(s) from collections=%s", len(spec_chunks) if isinstance(spec_chunks, list) else 0, selected_agents or ["auto-detect"])
    if not spec_chunks:
        logger.warning("[N6]   Spec RAG returned 0 chunks — check Qdrant collection data and selected_rag_agents")
    logger.info("[N6]   Code RAG: %d chunk(s)", len(code_chunks) if isinstance(code_chunks, list) else 0)
    logger.info("[N6]   Materials schedule: %s", "found" if mat_data else "not_found/skipped")
    dr_docs = (dr_data.get("documents") or []) if isinstance(dr_data, dict) else []
    logger.info("[N6]   Doc register search: %d doc(s) found", len(dr_docs))
    logger.info("[N6]   Flags after retrieval: %s", flags)
    logger.info(_banner("Node 6 ── execute_retrieval  COMPLETE"))

    # Uploaded RFI-attachment drawings (analyzed in Node 1) join the register
    # drawings so they flow into the context, citations, and confidence alike.
    if uploaded_dwgs:
        logger.info("[N6]   + %d uploaded drawing sheet(s) from RFI attachments", len(uploaded_dwgs))

    return {
        "ifc_docs": ifc_docs,
        "drawing_analyses": uploaded_dwgs + drawings,
        "drawings_skipped": skipped,
        "spec_chunks": spec_chunks,
        "code_chunks": code_chunks,
        "materials_data": mat_data,
        "doc_register_result": dr_data,
        "flags": flags,
    }


# ── Node 7 ─────────────────────────────────────────────────────────────────
async def gap_analysis(state: RFIReviewState) -> dict:
    is_rev = state.get("is_revision")
    prior_id = state.get("prior_rfi_id")
    logger.info(_banner(f"Node 7 ── gap_analysis  |  is_revision={is_rev}  prior_rfi_id={prior_id}"))

    if state.get("_early_stop"):
        logger.info("[N7] Skipping — _early_stop=True")
        return {}
    if not is_rev:
        logger.info("[N7] Skipping — not a revision RFI")
        return {}
    if not prior_id:
        logger.warning("[N7] is_revision=True but prior_rfi_id=None — cannot load prior responses, skipping gap analysis")
        return {}
    settings = get_settings()
    auth = state["auth"]
    pid = state["project_id"]
    try:
        prior = await asyncio.to_thread(
            rfi_tools.load_rfi_responses, project_id=pid, rfi_id=prior_id, auth=auth
        )
        logger.info("[N7] Loaded %d prior response(s) for RFI %s", len(prior) if isinstance(prior, list) else 0, prior_id)
    except Exception as e:
        logger.warning("[N7] Failed to load prior responses for RFI %s: %s", prior_id, e)
        prior = []
    llm = ChatOpenAI(
        model=settings.rfi_planner_model,
        temperature=0,
        max_tokens=400,
        api_key=settings.openai_api_key,
    )
    prompt = GAP_PROMPT.format(
        prior_rfi_id=prior_id,
        prior_responses=json.dumps(prior)[:3000],
        current_rfi=json.dumps(state.get("rfi_data", {}))[:2000],
    )
    try:
        resp = await llm.ainvoke([HumanMessage(content=prompt)])
        raw = re.sub(r"^```(?:json)?|```$", "", resp.content.strip(), flags=re.MULTILINE).strip()
        gap = json.loads(raw)
    except Exception:
        gap = {"summary": "gap analysis unavailable", "still_missing": []}
    ctx = GAP_CONTEXT_TEMPLATE.format(
        prior_rfi_id=prior_id,
        summary=gap.get("summary", ""),
        still_missing=", ".join(gap.get("still_missing", []) or []),
    )
    logger.info(_banner("Node 7 ── gap_analysis  COMPLETE"))
    return {"prior_rfi_data": {"responses": prior}, "gap_analysis": gap, "gap_context": ctx}


# ── Node 8 ─────────────────────────────────────────────────────────────────
def _assemble_context(state: RFIReviewState) -> tuple[str, int]:
    parts: list[str] = []
    used = 0

    def add(label: str, text: str) -> bool:
        nonlocal used
        block = f"\n## {label}\n{text}\n"
        t = _tok(block)
        if used + t > AI_CONTEXT_TOKEN_CAP:
            logger.warning("[N8-CTX] TOKEN CAP reached at %d/%d — dropping: %s (%d tokens)",
                           used, AI_CONTEXT_TOKEN_CAP, label[:60], t)
            return False
        parts.append(block)
        used += t
        logger.info("[N8-CTX]   + %-55s  %4d tokens  (total %d/%d)", label[:55], t, used, AI_CONTEXT_TOKEN_CAP)
        return True

    logger.info("[N8-CTX] ── Assembling context (cap=%d tokens) ──", AI_CONTEXT_TOKEN_CAP)

    # Register-scan transparency (no-attachment RFIs): the draft must state
    # what was scanned and what was found — including the none-found case
    rs = state.get("register_scan") or {}
    if rs.get("verdict") in ("found_relevant", "none_relevant"):
        lines = [
            f"No documents were attached to this RFI. The AI matched the question against "
            f"all {rs.get('scanned_count', 0)} Document Register documents (metadata match), "
            f"shortlisted {rs.get('candidates_considered', 0)}, and deep-read {rs.get('read_count', 0)}.",
        ]
        for d in (rs.get("relevant") or [])[:8]:
            tag = "READ" if d.get("deep_read") else "related, not read"
            rev = f" (Rev {d.get('revision')})" if d.get("revision") else ""
            lines.append(
                f"- [{tag}] {d.get('document_no') or d.get('file_name')} — "
                f"{d.get('title')}{rev}: {d.get('reason', '')}"
            )
        if rs["verdict"] == "none_relevant":
            lines.append("NO relevant document was found in the register for this question — say this "
                         "explicitly in the report.")
        # Context only — the report's "## Document Register Scan" section is
        # injected deterministically in format_and_post (exact numbers, always
        # present), never left to the drafting LLM.
        add("Document Register Scan (context — do not write a section for this; it is added automatically)",
            "\n".join(lines))

    dwg_list = state.get("drawing_analyses", []) or []
    logger.info("[N8-CTX] Drawings: %d available", len(dwg_list))
    for d in dwg_list:
        line = (
            f"[DWG] {d.get('doc_number')} Rev {d.get('revision')} "
            f"({d.get('transmittal_ref')}, {d.get('date_transmitted')}) — "
            f"{d.get('key_finding','')}"
        )
        if not add("Drawing", line):
            break

    # Closed-RFI precedents — this project's past signed answers (Tool 2 memory)
    precedents = state.get("precedent_rfis", []) or []
    logger.info("[N8-CTX] Closed-RFI precedents: %d available", len(precedents))
    for p in precedents:
        line = (
            f"[CLOSED RFI {p.get('rfi_number') or p.get('rfi_id')}] "
            f"(similarity {p.get('score', 0):.2f}) "
            f"Q: {p.get('title', '')} — {(p.get('question') or '')[:400]} "
            f"SIGNED ANSWER: {(p.get('official_response') or '')[:600]}"
        )
        if not add("Closed RFI Precedent", line):
            break

    spec_list = state.get("spec_chunks", []) or []
    logger.info("[N8-CTX] Spec RAG chunks: %d available", len(spec_list))
    for s in spec_list:
        if not add("Spec", str(s)[:600]):
            break

    code_list = state.get("code_chunks", []) or []
    logger.info("[N8-CTX] Code RAG chunks: %d available", len(code_list))
    for c in code_list:
        if not add("Code", str(c)[:600]):
            break

    mat = state.get("materials_data") or {}
    if mat:
        add("Materials", json.dumps(mat)[:600])
    else:
        logger.info("[N8-CTX] Materials: none")

    # Include document register search results
    dr = state.get("doc_register_result") or {}
    dr_docs = dr.get("documents") or []
    logger.info("[N8-CTX] Doc register search results: %d doc(s)", len(dr_docs))
    if dr_docs:
        dr_text = "\n".join(
            f"- {d.get('doc_number', '')} Rev {d.get('revision', '')} | "
            f"{d.get('title', d.get('doc_name', ''))}"
            for d in dr_docs[:10]
        )
        add("Document Register Search", dr_text)

    # Include RFI attachment texts (question docs) — truncate per doc to avoid one doc consuming all tokens
    att_list = state.get("attachment_texts", []) or []
    logger.info("[N8-CTX] RFI attachment texts: %d available", len(att_list))
    for att in att_list:
        text_trunc = att.get("extracted_text", "")[:24000]  # ~6000 tokens max per doc
        if not add("RFI Attachment: " + att.get("name", ""), text_trunc):
            break

    # Include AI Review reference doc texts (labeled as spec docs so LLM cites under ## Specification references)
    ref_list = state.get("ai_ref_doc_texts", []) or []
    logger.info("[N8-CTX] AI ref doc texts (user-provided specs): %d available", len(ref_list))
    for ref in ref_list:
        text_trunc = ref.get("extracted_text", "")[:24000]  # ~6000 tokens max per doc
        if not add("Specification Document (user-provided): " + ref.get("name", ""), text_trunc):
            break

    logger.info("[N8-CTX] ── Context assembled: %d tokens from %d section(s) ──", used, len(parts))
    if used == 0:
        logger.warning("[N8-CTX] WARNING: Context is EMPTY — LLM will have no evidence to cite")

    return "".join(parts), used


async def assemble_and_draft(state: RFIReviewState) -> dict:
    if state.get("_early_stop"):
        return {}

    settings = get_settings()
    logger.info(_banner("Node 8 ── assemble_and_draft"))

    context, used = _assemble_context(state)
    logger.info("[N8] Context: %d tokens assembled (cap=%d)", used, AI_CONTEXT_TOKEN_CAP)

    data = state.get("rfi_data", {})
    form = state.get("form_fields", {})
    gap_block = state.get("gap_context", "") or ""

    dwg_list = state.get("drawing_analyses", []) or []
    n_uploaded = sum(1 for d in dwg_list if d.get("source") == "rfi_attachment")
    n_scan_sheets = sum(1 for d in dwg_list if d.get("source") == "register_scan")
    att_list = state.get("attachment_texts") or []
    n_uploaded_atts = sum(1 for a in att_list if a.get("source") != "register_scan")
    n_scan_docs = (state.get("register_scan") or {}).get("read_count") or 0
    floors_val = form.get("floors_selected") or []
    docs_reviewed = (
        f"{len(dwg_list) - n_uploaded - n_scan_sheets} IFC register drawing(s), "
        f"{n_uploaded} uploaded drawing sheet(s), "
        f"{n_uploaded_atts} attachment document(s), "
        f"{len(state.get('spec_chunks') or [])} specification excerpt(s), "
        f"{len(state.get('code_chunks') or [])} code excerpt(s)"
    )
    if n_scan_docs:
        docs_reviewed += (
            f", {n_scan_docs} document(s) found by AI Document Register scan"
        )
    draft_user = DRAFT_USER.format(
        rfi_id=state["rfi_id"],
        title=data.get("title", ""),
        description=(data.get("description") or "")[:1500],
        rfi_type=form.get("rfi_type", ""),
        discipline=form.get("discipline") or data.get("discipline") or "",
        floors=", ".join(str(f) for f in floors_val) if isinstance(floors_val, list) else str(floors_val),
        spec_section=form.get("spec_section", "") or "",
        drawing_refs=form.get("drawing_refs", "") or "",
        docs_reviewed=docs_reviewed,
        gap_block=gap_block,
        context_block=context or "(no evidence retrieved)",
    )

    logger.info("[N8] Calling draft model=%s (max_tokens=1800)", settings.rfi_draft_model)

    llm = ChatOpenAI(
        model=settings.rfi_draft_model,
        temperature=0,
        max_tokens=1800,
        api_key=settings.openai_api_key,
    )
    draft = None
    flags = list(state.get("flags", []) or [])
    for attempt in range(3):
        try:
            resp = await llm.ainvoke(
                [SystemMessage(content=DRAFT_SYSTEM),
                 HumanMessage(content=draft_user)]
            )
            draft = resp.content
            logger.info("[N8] Draft generated: %d chars (attempt %d)", len(draft or ""), attempt + 1)
            break
        except Exception as e:
            logger.warning("[N8] Draft attempt %d FAILED: %s", attempt + 1, e)
            await asyncio.sleep(2 ** attempt)
    if draft is None:
        logger.error("[N8] Draft generation FAILED after 3 attempts — appending flag draft_generation_failed")
        flags.append("draft_generation_failed")

    # Confidence heuristic (recalibrated so full evidence clears CONF_HIGH=0.80
    # instead of topping out at 0.85 with High≥0.80 — the old ceiling made
    # "High" nearly unreachable in practice)
    score = 0.45
    if state.get("drawing_analyses"):
        score += 0.25
    if state.get("spec_chunks"):
        score += 0.15
    if state.get("code_chunks") or state.get("ai_ref_doc_texts"):
        score += 0.10
    if "spec_retrieval_failed" in flags:
        score -= 0.20
    if "draft_generation_failed" in flags:
        score = 0.0
    score = max(0.0, min(1.0, score))

    # Confidence floor: below it the draft is saved held back — citations stay
    # visible, but no suggested response is offered for adoption.
    if score < settings.rfi_confidence_floor and "held_back_low_confidence" not in flags:
        flags.append("held_back_low_confidence")

    logger.info("[N8] DONE: draft=%d chars, confidence=%.2f (%s), flags=%s",
                len(draft or ""), score, confidence_label(score), flags)
    logger.info(_banner("Node 8 ── assemble_and_draft  COMPLETE"))

    return {
        "assembled_context": context,
        "context_token_count": used,
        "draft_response": draft,
        "confidence_score": score,
        "flags": flags,
    }


# ── Node 9 ─────────────────────────────────────────────────────────────────
_SUGGESTED_RE = re.compile(
    r"##\s*Draft response and recommendation\s*\n(.*)\Z",
    re.IGNORECASE | re.DOTALL,
)


def _extract_suggested_response(draft: str | None) -> str:
    """Pull the '## Draft response and recommendation' section out of the draft.

    This is the text the one-click adopt pre-fills into the official response —
    the rest of the draft (drawings, spec references, findings) stays analysis.
    Letter furniture (To:/Subject:/Dear/sign-off/placeholder brackets) is
    stripped so the suggestion is publishable as-is — same guarantee as the
    Assembler's proposal.
    """
    if not draft:
        return ""
    m = _SUGGESTED_RE.search(draft)
    from backend.rfi_assembler.service import _strip_letter
    return _strip_letter(m.group(1).strip()) if m else ""


def _inject_register_scan_section(report: str, rs: dict | None) -> str:
    """Deterministically insert '## Document Register Scan' into the report.

    This is a transparency section whose numbers must be exact and whose
    presence must be guaranteed — so it is never left to the drafting LLM
    (which folds it into other sections or misstates counts)."""
    if not rs or rs.get("verdict") not in ("found_relevant", "none_relevant"):
        return report
    # Drop any LLM-written version to avoid duplicates
    report = re.sub(r"\n## Document Register Scan\b.*?(?=\n## |\Z)", "", report, flags=re.S)
    lines = [
        "## Document Register Scan",
        f"No documents were attached to this RFI, so the AI searched the project "
        f"Document Register: matched the question against all "
        f"{rs.get('scanned_count', 0)} document(s), shortlisted "
        f"{rs.get('candidates_considered', 0)}, deep-read {rs.get('read_count', 0)}.",
        "",
    ]
    rel = rs.get("relevant") or []
    if rs.get("verdict") == "none_relevant" or not rel:
        lines.append("**No relevant document was found in the register for this question.**")
    else:
        lines.append("| # | Document | Rev | Status | Why relevant |")
        lines.append("|---|----------|-----|--------|--------------|")
        for i, d in enumerate(rel, 1):
            status = "Read" if d.get("deep_read") else "Related (not read)"
            doc_label = f"{d.get('document_no') or d.get('file_name') or ''} — {d.get('title') or ''}".strip(" —")
            lines.append(f"| {i} | {doc_label} | {d.get('revision') or '-'} | {status} | {d.get('reason') or ''} |")
    section = "\n".join(lines)
    for anchor in ("\n## Drawings Reviewed", "\n## Findings"):
        idx = report.find(anchor)
        if idx >= 0:
            return report[:idx] + "\n\n" + section + "\n" + report[idx:]
    return report.rstrip() + "\n\n" + section + "\n"


_PROFILE_FIELD_LABELS = [
    ("document_type", "Type"),
    ("project_name", "Project"),
    ("project_no", "Project No"),
    ("client", "Client"),
    ("consultant", "Consultant"),
    ("contractor", "Contractor"),
    ("submittal_no", "Submittal No"),
    ("revision", "Rev"),
    ("date", "Date"),
    ("description", "Description"),
    ("approval_action", "Approval action"),
    ("issued_by", "Issued by"),
    ("response_by", "Response by"),
]


def _inject_document_details_section(report: str, attachments: list | None) -> str:
    """Deterministically insert '## Document Details' into the report.

    One block per read document: the document-control facts extracted from its
    cover/submittal page (client, consultant, contractor, approval action,
    consultant comments, drawing schedule) plus what AI vision saw on each
    drawing sheet — the full reading of the file, not just the RFI-relevant
    finding. Injected in code so presence and values never depend on the
    drafting LLM."""
    docs = [a for a in (attachments or []) if a.get("doc_profile") or a.get("sheet_details")]
    if not docs:
        return report
    report = re.sub(r"\n## Document Details\b.*?(?=\n## |\Z)", "", report, flags=re.S)

    def cell(v) -> str:
        return str(v).replace("|", "/").replace("\n", " ").strip()

    lines = ["## Document Details", "What the AI read from each document it reviewed."]
    for a in docs:
        src = (
            "found by AI Document Register scan"
            if a.get("source") == "register_scan" else "uploaded with the RFI"
        )
        lines += ["", f"### {a.get('name', 'Document')} ({src})"]
        profile = a.get("doc_profile") or {}
        rows = [(label, profile[key]) for key, label in _PROFILE_FIELD_LABELS if profile.get(key)]
        if rows:
            lines += ["| Field | Value |", "|-------|-------|"]
            lines += [f"| {label} | {cell(v)} |" for label, v in rows]
        listed = profile.get("drawings_listed") or []
        if listed:
            lines.append("\n**Drawings listed on the document:**")
            for d in listed:
                if isinstance(d, dict):
                    rev = f" Rev {d.get('rev')}" if d.get("rev") not in (None, "") else ""
                    lines.append(f"- {d.get('drawing_no', '')}{rev} — {d.get('title', '')}".rstrip(" —"))
                else:
                    lines.append(f"- {cell(d)}")
        comments = profile.get("consultant_comments") or []
        if comments:
            lines.append("\n**Consultant comments on the document:**")
            lines += [f"{i}. {cell(c)}" for i, c in enumerate(comments, 1)]
        for s in a.get("sheet_details") or []:
            if not (s.get("summary") or s.get("counts") or s.get("inventory")):
                continue
            head = s.get("doc_number") or "Sheet"
            dtype = f" ({s.get('drawing_type')})" if s.get("drawing_type") else ""
            lines.append(f"\n**{head}{dtype}:** {cell(s.get('summary') or '')}")
            inv = s.get("inventory") or []
            if inv:
                lines.append("Shown on this sheet:")
                lines += [f"- {cell(x)}" for x in inv]
            counts = s.get("counts") or {}
            if counts:
                counted = "; ".join(f"{k}: {v}" for k, v in counts.items())
                lines.append(f"Counted on this sheet: {counted}")
    section = "\n".join(lines)
    for anchor in ("\n## Drawings Reviewed", "\n## Findings"):
        idx = report.find(anchor)
        if idx >= 0:
            return report[:idx] + "\n\n" + section + "\n" + report[idx:]
    return report.rstrip() + "\n\n" + section + "\n"


async def format_and_post(state: RFIReviewState) -> dict:
    logger.info(_banner("Node 9 ── format_and_post"))

    # Guarantee the register-scan transparency section with exact numbers
    state["draft_response"] = _inject_register_scan_section(
        state.get("draft_response") or "", state.get("register_scan")
    )
    # Guarantee the per-document detail blocks (document-control facts + full
    # sheet readings) — inserted after the register-scan section
    state["draft_response"] = _inject_document_details_section(
        state["draft_response"], state.get("attachment_texts")
    )

    citations = []
    drawings_reviewed = []
    for d in state.get("drawing_analyses", []) or []:
        ref = f"{d.get('doc_number')} Rev {d.get('revision')} ({d.get('transmittal_ref')}, {d.get('date_transmitted')})"
        citations.append({"type": "DWG", "ref": ref, "excerpt": d.get("key_finding", "")})
        vision = d.get("vision") or {}
        drawings_reviewed.append(
            {
                "doc_number": d.get("doc_number"),
                "revision": d.get("revision"),
                "transmittal_ref": d.get("transmittal_ref"),
                "date_transmitted": d.get("date_transmitted"),
                "key_finding": d.get("key_finding"),
                # Full vision reading — the UI's expandable drawing detail
                "drawing_type": d.get("drawing_type") or "",
                "area_covered": d.get("area_covered") or "",
                "answers_rfi": d.get("answers_rfi") or "",
                "elements": d.get("rfi_relevant_elements") or [],
                "levels": d.get("levels") or [],
                "grids": d.get("grids") or [],
                "conflicts": d.get("conflicts_visible") or None,
                "revision_notes": d.get("revision_cloud_notes") or None,
                "summary": vision.get("sheet_summary", ""),
                "inventory": [
                    str(x) for x in (vision.get("sheet_inventory") or [])
                    if isinstance(x, (str, int, float))
                ][:14],
                "counts": {
                    k: v
                    for k, v in (vision.get("notable_counts") or {}).items()
                    if isinstance(v, (int, float)) and v > 0
                },
            }
        )
    for s in state.get("spec_chunks", []) or []:
        if isinstance(s, dict):
            ref = (s.get("ref") or "").strip().rstrip(":") or "Specification"
            excerpt = (s.get("text") or "").strip()[:220] or str(s)[:220]
        else:
            ref, excerpt = "Specification", str(s)[:220]
        citations.append({"type": "SPEC", "ref": ref, "excerpt": excerpt})
    for c in state.get("code_chunks", []) or []:
        if isinstance(c, dict):
            ref = (c.get("ref") or "").strip().rstrip(":") or "Code"
            excerpt = (c.get("text") or "").strip()[:220] or str(c)[:220]
        else:
            ref, excerpt = "Code", str(c)[:220]
        citations.append({"type": "CODE", "ref": ref, "excerpt": excerpt})

    n_dwg = sum(1 for c in citations if c["type"] == "DWG")
    n_spec = sum(1 for c in citations if c["type"] == "SPEC")
    n_code = sum(1 for c in citations if c["type"] == "CODE")
    logger.info("[N9] Citations: %d drawings, %d spec, %d code", n_dwg, n_spec, n_code)

    score = state.get("confidence_score", 0.0)
    processing_time_ms = int((time.time() - state.get("_start_time", time.time())) * 1000)
    logger.info("[N9] processing_time_ms=%d  confidence=%.2f (%s)", processing_time_ms, score, confidence_label(score))
    _form = state.get("form_fields") or {}
    held_back = (
        score < get_settings().rfi_confidence_floor
        or "draft_generation_failed" in (state.get("flags") or [])
    )
    suggested = "" if held_back else _extract_suggested_response(state.get("draft_response"))
    if held_back:
        logger.info("[N9] HELD BACK: confidence %.2f below floor %.2f — no suggested_response offered",
                    score, get_settings().rfi_confidence_floor)
    note = {
        "rfi_id": state["rfi_id"],
        "project_id": state["project_id"],
        "duplicate_match": state.get("duplicate_match"),
        "related_rfis": [
            {"rfi_number": r.get("rfi_number"), "title": r.get("title"), "score": round(r.get("score", 0), 3)}
            for r in (state.get("related_rfis") or [])
        ],
        "precedent_rfis": [
            {"rfi_number": p.get("rfi_number"), "title": p.get("title"), "score": round(p.get("score", 0), 3)}
            for p in (state.get("precedent_rfis") or [])
        ],
        "confidence_score": round(score, 2),
        "confidence_label": confidence_label(score),
        "planner_reasoning": (state.get("retrieval_plan") or {}).get("planner_reasoning", ""),
        "drawings_reviewed": drawings_reviewed,
        "drawings_skipped": state.get("drawings_skipped", []),
        "evidence_citations": citations,
        "flags": state.get("flags", []),
        "escalation_triggers": state.get("escalation_triggers", []),
        "gap_analysis": state.get("gap_analysis"),
        "register_scan": state.get("register_scan"),
        "draft_response": state.get("draft_response"),
        "suggested_response": suggested,
        "held_back": held_back,
        "processing_time_ms": processing_time_ms,
        "agent_version": AGENT_VERSION,
        "rfi_type": _form.get("rfi_type", ""),
        "selected_rag_agents": state.get("selected_rag_agents", []),
        "rfi_attachments_used": [
            {
                "name": a.get("name", ""),
                "pages": a.get("pages", 0),
                "chars": a.get("chars", 0),
                "is_drawing": bool(a.get("is_drawing")),
                "source": "register_scan" if a.get("source") == "register_scan" else "uploaded",
                "profile": a.get("doc_profile") or None,
                "sheets": a.get("sheet_details") or [],
            }
            for a in (state.get("attachment_texts") or [])
        ],
        "ifc_transmittals": list({
            d.get("transmittal_name") or d.get("transmittal_ref", "")
            for d in (state.get("ifc_docs") or {}).values()
            if d.get("transmittal_ref") or d.get("transmittal_name")
        }),
        "ifc_docs_checked": [
            {
                "doc_number": d.get("doc_number", ""),
                "transmittal_ref": d.get("transmittal_ref", ""),
                "doc_title": d.get("doc_title", ""),
                "transmittal_name": d.get("transmittal_name", ""),
            }
            for d in (state.get("ifc_docs") or {}).values()
        ],
    }

    # Post to Zepth (unless dry-run)
    if state.get("_dry_run"):
        logger.info("[N9] Dry-run mode — skipping API calls, returning note only")
        return {"ai_review_note": note}

    # 1) Save via dedicated AI review API
    logger.info("[N9] Calling saveAiReview: rfi_id=%s draft_chars=%d approval_status=pending",
                state["rfi_id"], len(state.get("draft_response") or ""))
    try:
        await asyncio.to_thread(
            rfi_tools.save_ai_review,
            rfi_id=state["rfi_id"],
            auth=state["auth"],
            ai_review_text=state.get("draft_response") or "(no draft)",
            approval_status="pending",
            review_meta=note,
        )
        logger.info("[N9] saveAiReview: SUCCESS — review saved to rfi_ai_reviews table")
    except Exception as e:
        # A lost save means the run produced nothing visible — surface it so the
        # service marks ai_review_status='failed' instead of logging fake success.
        logger.error("[N9] saveAiReview: FAILED — %s", e)
        raise

    # 2) Post the review into the RFI response timeline
    logger.info("[N9] Calling addResponse: rfi_id=%s response_type='AI Review'", state["rfi_id"])
    try:
        await asyncio.to_thread(
            rfi_tools.add_response,
            project_id=state["project_id"],
            rfi_id=state["rfi_id"],
            user_id=state["user_id"],
            response_type="AI Review",
            response_text=state.get("draft_response") or "(no draft)",
            auth=state["auth"],
            review_meta=note,
        )
        logger.info("[N9] addResponse: SUCCESS")
    except Exception as e:
        logger.error("[N9] addResponse: FAILED — %s", e)
        note.setdefault("flags", []).append("post_response_failed")

    logger.info("[N9] COMPLETE: total_time=%dms  confidence=%s  flags=%s",
                processing_time_ms, confidence_label(score), note.get("flags", []))
    logger.info(_banner("Node 9 ── format_and_post  COMPLETE"))

    return {"ai_review_note": note}


def build_rfi_review_graph():
    g = StateGraph(RFIReviewState)
    g.add_node("load_rfi", load_rfi)
    g.add_node("detect_revision", detect_revision)
    g.add_node("duplicate_check", duplicate_check)
    g.add_node("retrieval_planner", retrieval_planner)
    g.add_node("validate_plan", validate_plan)
    g.add_node("execute_retrieval", execute_retrieval)
    g.add_node("gap_analysis", gap_analysis)
    g.add_node("assemble_and_draft", assemble_and_draft)
    g.add_node("format_and_post", format_and_post)

    g.set_entry_point("load_rfi")
    g.add_edge("load_rfi", "detect_revision")
    g.add_edge("detect_revision", "duplicate_check")
    g.add_edge("duplicate_check", "retrieval_planner")
    g.add_edge("retrieval_planner", "validate_plan")
    g.add_edge("validate_plan", "execute_retrieval")
    g.add_edge("execute_retrieval", "gap_analysis")
    g.add_edge("gap_analysis", "assemble_and_draft")
    g.add_edge("assemble_and_draft", "format_and_post")
    g.add_edge("format_and_post", END)

    return g.compile()
