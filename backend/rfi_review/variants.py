"""On-demand alternative drafts for the Drafter's suggested response (Tool 1).

One cheap LLM call rewrites the EXISTING draft in three distinct styles over
the same analysis — no pipeline re-run, no new evidence gathering. Persisted
into review_meta.suggested_alternatives (merge-update via Core) so they
survive reloads; regenerating replaces the previous set.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from backend.config import get_settings
from backend.rfi_assembler.service import _service_auth, _soft_clean, _strip_letter
from backend.rfi_manager import core_client
from backend.rfi_review import api_helpers as rfi_tools

logger = logging.getLogger(__name__)

VARIANTS_SYSTEM = """You rewrite a construction RFI draft response in three distinct styles,
all grounded in the SAME analysis. Never invent facts not present in the inputs.

The three styles:
1. "concise"  — the shortest correct answer; direct, no preamble.
2. "detailed" — full reasoning with the drawing/spec citations woven in.
3. "cautious" — flags the open questions, requests the missing information,
   and routes direction to the consultant where evidence is incomplete.

Rules for every variant:
- Plain text only: no markdown emphasis (no ** or #), no letter formatting
  (no To:/Subject:/Dear/sign-off), no placeholder brackets like [Name].
- FORMAT like a professional RFI response, never one flat paragraph:
  a short opening line, numbered points (1. 2. 3.) for findings or evidence,
  hyphen bullets for requested information, and a blank line between sections.
  The "concise" variant may be a single short paragraph plus a one-line ask;
  "detailed" and "cautious" MUST use the numbered/bulleted structure.
- Self-contained and publishable as-is.

Return STRICT JSON only:
{"variants": [{"style": "concise", "text": "..."},
              {"style": "detailed", "text": "..."},
              {"style": "cautious", "text": "..."}]}"""


GUIDED_SYSTEM = """You rewrite a construction RFI draft response following the USER'S BRIEF.
The brief is a direct chat instruction with FULL authority over the output —
format (mail/letter/plain/bullets), tone, language, structure, length,
emphasis, recipients, and any extra context it supplies (incorporate that
context as authoritative). Whatever the brief asks, do it — LITERALLY:
'20 words' means at most about 20 words; 'one line' means one line;
'in Arabic' means Arabic.

Only these limits are permanent:
- Stay truthful to the analysis: never invent project facts the evidence and
  the brief do not supply. If the brief asks for something the evidence
  cannot support, address it as an open point rather than fabricating.
- NEVER use placeholder brackets like [Your Name] — if a signature line is
  needed, end with 'Regards,' alone; the human signs.
- No markdown emphasis (no ** or #) — the text lands in plain-text boxes.

Defaults ONLY when the brief says nothing about format: professional RFI
response structure — short opening line, numbered points for findings,
hyphen bullets for requests, blank lines between sections.

Return STRICT JSON only: {"text": "..."}"""


async def generate_variants(rfi_id: str, project_id: int = 0, guidance: str = "",
                            user_id: int = 0) -> dict:
    """Build rewrites of the current draft; save + return them.

    PER-USER: generated alternatives belong to whoever generated them
    (suggested_alternatives_by_user[user_id]) — one person's brief-tailored
    draft must never appear on another user's screen. The Drafter's base
    suggestion stays shared; everything generated on demand is personal.

    Without guidance: three styles (concise/detailed/cautious) replacing the
    user's previous set. With guidance: ONE tailored rewrite following the
    brief, prepended as style 'custom' while the user's styled set is kept."""
    settings = get_settings()
    auth = _service_auth()

    review = await asyncio.to_thread(rfi_tools.get_ai_review, rfi_id=str(rfi_id), auth=auth)
    meta = (review or {}).get("review_meta") or {}
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except (ValueError, TypeError):
            meta = {}
    base = meta.get("suggested_response") or ""
    # The transparency sections (register-scan table, document-control facts)
    # open the report but carry no styling substance — strip them so the
    # excerpt budget stays on the Findings and the draft. A compact facts line
    # is re-added below so briefs like "mention the submittal number" still
    # have the document-control values to draw on.
    analysis = (review or {}).get("ai_review_text") or ""
    analysis = re.sub(
        r"\n## Document (?:Register Scan|Details)\b.*?(?=\n## |\Z)", "", analysis, flags=re.S
    )[:3500]
    _FACT_FIELDS = (
        ("submittal_no", "Submittal No"), ("revision", "Rev"), ("date", "Date"),
        ("approval_action", "Approval action"), ("client", "Client"),
        ("consultant", "Consultant"), ("contractor", "Contractor"),
        ("description", "Description"),
    )
    fact_lines = []
    for a in meta.get("rfi_attachments_used") or []:
        p = a.get("profile") or {}
        bits = [f"{label} {p[key]}" for key, label in _FACT_FIELDS if p.get(key)]
        if bits:
            fact_lines.append(f"- {a.get('name', 'Document')}: " + "; ".join(bits))
    if fact_lines:
        analysis += (
            "\n\nDocument-control facts from the documents reviewed "
            "(authoritative — use these when the brief asks for them):\n"
            + "\n".join(fact_lines)[:700]
        )
    if not base and not analysis:
        return {"status": "error", "reason": "no AI review to derive variants from"}

    guidance = (guidance or "").strip()[:600]
    llm = ChatOpenAI(model=settings.rfi_draft_model, temperature=0.5, max_tokens=1600,
                     api_key=settings.openai_api_key)
    user_msg = (
        f"Current draft response:\n{base or '(none — derive from the analysis)'}\n\n"
        f"Analysis (the source of truth):\n{analysis}"
    )
    if guidance:
        user_msg += f"\n\nThe user's brief (follow it):\n{guidance}"
    system = GUIDED_SYSTEM if guidance else VARIANTS_SYSTEM

    parsed: dict | None = None
    for attempt in range(2):
        try:
            resp = await llm.ainvoke([SystemMessage(content=system), HumanMessage(content=user_msg)])
            raw = re.sub(r"^```(?:json)?|```$", "", resp.content.strip(), flags=re.MULTILINE).strip()
            parsed = json.loads(raw)
            break
        except Exception as e:  # noqa: BLE001 — retry once on any parse/API hiccup
            logger.warning("[VARIANTS] attempt %d failed: %s", attempt + 1, e)
            await asyncio.sleep(1)
    if not parsed:
        return {"status": "error", "reason": "variant generation failed"}

    if guidance:
        custom_text = _soft_clean(str(parsed.get("text") or ""))
        if not custom_text:
            return {"status": "error", "reason": "no guided draft produced"}
        # Prepend the brief-driven draft; keep THIS USER's styled set only
        by_user = meta.get("suggested_alternatives_by_user") or {}
        mine = by_user.get(str(user_id)) if isinstance(by_user, dict) else None
        existing = [v for v in (mine or []) if isinstance(v, dict) and v.get("style") != "custom"]
        variants = [{"style": "custom", "text": custom_text}] + existing[:3]
    else:
        variants = [
            {"style": str(v.get("style") or "alternative"), "text": _strip_letter(str(v.get("text") or ""))}
            for v in (parsed.get("variants") or []) if v.get("text")
        ][:3]
        if not variants:
            return {"status": "error", "reason": "no variants produced"}

    await asyncio.to_thread(
        core_client._post,
        "/request-for-information/saveDraftVariants",
        {"rfi_id": str(rfi_id), "user_id": int(user_id), "variants": variants},
    )
    logger.info("[VARIANTS] RFI %s → %d styled drafts", rfi_id, len(variants))
    return {"status": "success", "variants": variants}
