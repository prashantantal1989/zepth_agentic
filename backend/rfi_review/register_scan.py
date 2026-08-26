"""No-attachment fallback for the Drafter (Tool 1): scan the Document Register.

When an RFI arrives with no attachments, the review would otherwise run on thin
evidence. This module:

1. MATCHES the question against the ENTIRE register catalog — metadata only
   (document number, title, filename, description), one batched embeddings
   call + exact-code boosts. No file is opened at this stage.
2. EXTRACTS the top candidates cheaply (PyMuPDF text; vision OCR only for
   scanned docs) and CONFIRMS relevance with one LLM call over the previews.
3. DEEP-READS at most RFI_SCAN_DEEP_READ_MAX confirmed documents through the
   same pipeline attachments use (drawings get the full vision analysis via
   the caller merging pdf_bytes into the attachment flow).

Every stage's numbers are reported for transparency (scanned N, candidates M,
read K). Fail-open: any error degrades to verdict "scan_failed" and the
review continues untouched. Confidential documents never reach this module —
the Core endpoint excludes them.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import re

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from backend.config import get_settings
from backend.rag.embeddings import get_embeddings
from backend.rfi_review import api_helpers as rfi_tools

logger = logging.getLogger(__name__)

_DWG_CODE_RE = re.compile(r"\b([A-Z]{1,4}-\d{2,5}(?:-[A-Z0-9]+)*)\b")
_SPEC_RE = re.compile(r"\b(\d{2}\s\d{2}\s\d{2}|\d{5,6})\b")

JUDGE_SYSTEM = """You judge which project Document Register documents are relevant to a
construction RFI question. You see each document's metadata and a text preview.

Be strict: "same project" or "same discipline" alone is NOT relevance — the
document must plausibly help ANSWER the question (it shows the element, area,
system, specification or detail the question is about).

Return STRICT JSON only:
{"docs": [{"id": <id>, "relevant": true/false, "reason": "<one line why / why not>"}]}"""


def _cos(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(x * x for x in b)) or 1.0
    return dot / (na * nb)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


async def scan_register(*, question: str, project_id: int, auth,
                        rfi_title: str = "", rfi_description: str = "") -> dict:
    """Returns {"meta": {...}, "texts": [extract dicts with pdf_bytes kept]}.

    The caller merges `texts` into attachment_texts BEFORE the uploaded-drawing
    vision block, so drawing-like register finds get the full vision treatment
    exactly like uploaded attachments.
    """
    settings = get_settings()
    meta: dict = {"verdict": "none_relevant", "scanned_count": 0,
                  "candidates_considered": 0, "read_count": 0, "relevant": []}
    out = {"meta": meta, "texts": []}

    # ── 1. Catalog fetch (metadata only, confidential excluded server-side) ──
    resp = await asyncio.to_thread(
        rfi_tools._post, "/request-for-information/registerDocs", auth,
        {"project_id": project_id}, "register catalog",
    )
    docs = (resp or {}).get("docs") if isinstance(resp, dict) else None
    if not docs:
        logger.info("[REG-SCAN] register empty or unavailable — verdict none_relevant")
        return out

    # Dedupe true revisions only: same document number AND same title.
    # Registers reuse a document number across different files, so keying on
    # the number alone collapses distinct documents.
    seen: set[str] = set()
    catalog: list[dict] = []
    for d in docs:
        key = _norm(f"{d.get('document_no') or ''}|{d.get('title') or ''}") or f"id{d.get('id')}"
        if key in seen:
            continue
        seen.add(key)
        catalog.append(d)
    meta["scanned_count"] = len(catalog)

    # ── 2. Metadata match: one batched embeddings call over the whole catalog ──
    metas = [
        f"{d.get('document_no') or ''} | {d.get('title') or ''} | "
        f"{d.get('file_name') or ''} | {(d.get('description') or '')[:200]}"
        for d in catalog
    ]
    vectors = await asyncio.to_thread(
        get_embeddings, [question[:2000]] + metas, settings.openai_api_key
    )
    q_vec, doc_vecs = vectors[0], vectors[1:]

    # Exact-code boost: codes the question literally cites always surface
    q_codes = {_norm(c) for c in _DWG_CODE_RE.findall(question)}
    q_codes |= {_norm(c) for c in _SPEC_RE.findall(question)}
    q_codes.discard("")

    scored: list[tuple[float, bool, dict]] = []
    for d, vec, m in zip(catalog, doc_vecs, metas):
        sim = _cos(q_vec, vec)
        nm = _norm(m)
        boosted = any(c and c in nm for c in q_codes)
        scored.append((sim + (0.5 if boosted else 0.0), boosted, d))
    scored.sort(key=lambda t: t[0], reverse=True)

    threshold = settings.rfi_scan_sim_threshold
    candidates = [(s, b, d) for s, b, d in scored if b or s >= threshold][:settings.rfi_scan_judge_max]
    meta["candidates_considered"] = len(candidates)
    if not candidates:
        logger.info("[REG-SCAN] %d docs matched by metadata, none above threshold %.2f",
                    len(catalog), threshold)
        return out

    # ── 3. Cheap extraction of candidates (text layer ≈ free; OCR capped) ──
    from backend.rfi_review.graph import _extract_text_from_doc  # late import (graph imports us)

    def _doc_meta(d: dict) -> dict:
        # Prefer the signed download URL (absolute → direct download); only
        # fall back to the legacy id-based strategies when no URL exists.
        url = d.get("download_url") or d.get("file_url") or ""
        m = {"doc_name": d.get("file_name") or d.get("title"),
             "file_name": d.get("file_name") or "", "doc_url": url}
        if not url:
            m["dc_documents_id"] = d.get("id")
        return m

    ext_tasks = [
        _extract_text_from_doc(_doc_meta(d), auth, project_id, source="doc_register")
        for _, _, d in candidates
    ]
    extracts = await asyncio.gather(*ext_tasks, return_exceptions=True)
    cand_rows = []
    for (score, boosted, d), ext in zip(candidates, extracts):
        ok = isinstance(ext, dict)
        cand_rows.append({
            "id": d.get("id"), "document_no": d.get("document_no") or "",
            "title": d.get("title") or "", "file_name": d.get("file_name") or "",
            "revision": d.get("revision") or "", "score": round(score, 3),
            "extract": ext if ok else None,
            "preview": (ext.get("extracted_text") or "")[:1200] if ok else "(could not be opened)",
        })

    # ── 4. One judge call over previews ──
    llm = ChatOpenAI(model=settings.rfi_draft_model, temperature=0, max_tokens=900,
                     api_key=settings.openai_api_key)
    judge_input = f"RFI question:\n{question[:1500]}\n\nCandidate documents:\n" + "\n\n".join(
        f"[id={c['id']}] {c['document_no']} — {c['title']} (file: {c['file_name']}, rev {c['revision'] or '-'})\n"
        f"Preview: {c['preview']}"
        for c in cand_rows
    )
    verdicts: dict[int, dict] = {}
    try:
        r = await llm.ainvoke([SystemMessage(content=JUDGE_SYSTEM), HumanMessage(content=judge_input)])
        raw = re.sub(r"^```(?:json)?|```$", "", r.content.strip(), flags=re.MULTILINE).strip()
        for v in (json.loads(raw).get("docs") or []):
            try:
                verdicts[int(v.get("id"))] = v
            except (TypeError, ValueError):
                continue
    except Exception as e:  # noqa: BLE001 — judge failure degrades to score order
        logger.warning("[REG-SCAN] judge call failed (%s) — falling back to score order", e)
        for c in cand_rows[:3]:
            verdicts[int(c["id"])] = {"relevant": True, "reason": "top metadata match (judge unavailable)"}

    relevant_rows = [c for c in cand_rows if verdicts.get(int(c["id"]), {}).get("relevant")]

    # ── 5. Deep-read cap: only the top K confirmed docs feed the analysis ──
    max_reads = settings.rfi_scan_deep_read_max
    read = 0
    for c in relevant_rows:
        deep = read < max_reads and c["extract"] is not None
        if deep:
            ext = dict(c["extract"])
            ext["name"] = f"{c['document_no']} — {c['title']}".strip(" —") or ext.get("name", "")
            ext["source"] = "register_scan"
            out["texts"].append(ext)
            read += 1
        meta["relevant"].append({
            "id": c["id"], "document_no": c["document_no"], "title": c["title"],
            "file_name": c["file_name"], "revision": c["revision"],
            "reason": verdicts.get(int(c["id"]), {}).get("reason", ""),
            "deep_read": deep,
        })
    meta["relevant"] = meta["relevant"][:10]
    meta["read_count"] = read
    meta["verdict"] = "found_relevant" if relevant_rows else "none_relevant"
    logger.info("[REG-SCAN] scanned=%d candidates=%d relevant=%d read=%d verdict=%s",
                meta["scanned_count"], meta["candidates_considered"],
                len(relevant_rows), read, meta["verdict"])
    return out
