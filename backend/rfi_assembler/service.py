"""Tool 6 — the Assembler: one proposed official response from many voices.

Charter (PDF role table + planner):
- "When all reviewers respond, merges their comments plus the AI draft into
  one proposed official response for the manager to sign."
- DRAFT-level autonomy: one deliberate human click adopts it; it never sends
  anything to the contractor itself. Signing is human-only, permanently.
- Contradictory reviewer positions → the proposal is WITHHELD and the manager
  is escalated with both positions quoted (via the Messenger).
- The manager's initial response text is context, never the signed answer.
- join_mode 'any' stages → consolidate what exists, note the absentees.
- Single-reviewer / no-reviewer RFIs → the Assembler stays out (Tool 1's
  adopt covers those).
- Results live in rfi_ai_reviews.assembler (dedicated column — review re-runs
  clobber review_meta, never this).
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from backend.auth.user_token import UserTokenAuth
from backend.config import get_settings
from backend.rfi_manager import core_client
from backend.rfi_memory import store as memory_store
from backend.rfi_review import api_helpers as rfi_tools

logger = logging.getLogger(__name__)

ASSEMBLER_SYSTEM = """You consolidate a construction RFI's review round into ONE proposed
official response for the RFI Manager to sign. You merge; you never invent.

Rules:
- Use ONLY the reviewer responses, the AI draft, and the precedents provided.
- The manager's initial note (e.g. "Assigned to reviewers") is routing context,
  NOT a technical position — never treat it as an answer.
- Where reviewers agree, merge their position into clear response text.
- Where reviewers CONTRADICT each other on a technical point, do NOT pick a
  winner and do NOT paper over it — report it as a conflict with each
  reviewer's exact position.
- Attribute: every reviewer gets a one-line summary of their position.
- The proposed response must be self-contained, addressed to the contractor,
  and signable as-is. No meta-commentary about this consolidation.
- Write ONLY the response body. No letter formatting: no "To:", "Subject:",
  "Dear ...", and no signature block. NEVER use placeholder brackets like
  [Contractor's Name] or [Your Name] — if a name is not provided, write
  around it. The text must be publishable with zero edits.

Return STRICT JSON only:
{
  "proposed_response": "<full response text, or empty string if conflicts exist>",
  "per_reviewer_summary": [{"reviewer": "<name>", "role": "<step label>", "position": "<one line>"}],
  "conflicts": [{"topic": "<what they disagree on>", "positions": [{"reviewer": "<name>", "stance": "<their exact position>"}]}],
  "confidence": <0.0-1.0>
}"""

ASSEMBLER_USER = """RFI {reference} — {title}
Contractor question: {question}

Reviewer responses (signed review round):
{reviewer_block}

Manager's initial note (routing context only): {manager_note}

The Drafter's AI draft (cited analysis, reference material):
{ai_draft}

Closed-RFI precedents on this project (signed answers — align where relevant):
{precedent_block}

{absentee_note}"""


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()


_MD_DECOR_RE = re.compile(r"[*_`#]+")


def _strip_letter(text: str) -> str:
    """Hard guarantee: no letter furniture in the proposal, whatever the LLM
    copied from letter-formatted reviewer responses. Drops leading To:/Subject:/
    Dear lines, trailing sign-off blocks, placeholder brackets, and markdown
    bold/italic markers (the text lands in plain-text response boxes, where
    ** would show as literal stars). Matching sees through markdown decoration:
    '**To: Contractor**' is still a To: line."""
    lines = (text or "").strip().splitlines()

    def bare(ln: str) -> str:
        return _MD_DECOR_RE.sub("", ln).strip()

    while lines and (
        not lines[0].strip()
        or re.match(r"^(to|subject|ref|reference)\s*:", bare(lines[0]), re.I)
        or re.match(r"^dear\b[^\n]{0,80}[,:]?\s*$", bare(lines[0]), re.I)
    ):
        lines.pop(0)
    for i, ln in enumerate(lines):
        if re.match(r"^(best regards|kind regards|warm regards|regards|sincerely|respectfully|yours (faithfully|sincerely|truly))\b", bare(ln), re.I):
            lines = lines[:i]
            break
    out = "\n".join(lines).strip()
    out = re.sub(r"\[(?:your|the )?(?:name|position|title|company|contractor|recipient|sender)[^\]]*\]", "", out, flags=re.I)
    out = re.sub(r"\*\*(.+?)\*\*", r"\1", out, flags=re.S)
    out = re.sub(r"__(.+?)__", r"\1", out, flags=re.S)
    out = re.sub(r"[ \t]+\n", "\n", out).strip()
    return out or (text or "").strip()


def _service_auth() -> UserTokenAuth:
    settings = get_settings()
    return UserTokenAuth(
        token="", user_id=settings.ai_service_account_id,
        base_url=settings.rfi_ai_callback_base_url or settings.zepth_base_url,
        client_id=0, subdomain=settings.zepth_subdomain,
    )


def _save(rfi_id: str | int, payload: dict) -> None:
    """Persist into rfi_ai_reviews.assembler via Core (merge-safe column)."""
    core_client._post(  # same internal seam family as the manager's writes
        "/request-for-information/saveAssembler",
        {"rfi_id": str(rfi_id), "assembler": payload},
    )


async def compose(rfi_id: str, project_id: int = 0, trigger: str = "stage_completed",
                  variation: bool = False) -> dict:
    """Build (or decline to build) the consolidated proposed response.

    variation=True (manager clicked Regenerate): sample with mild temperature
    and ask for a different wording/structure — same facts, fresh phrasing."""
    settings = get_settings()
    auth = _service_auth()
    started = datetime.utcnow().isoformat()

    data = await asyncio.to_thread(core_client.get_manager_data, rfi_id)
    if not data:
        return {"status": "error", "reason": "managerData unavailable"}
    rfi = data.get("rfi") or {}
    project_id = project_id or rfi.get("project_id") or 0
    reference = rfi.get("reference_id") or f"RFI {rfi_id}"
    manager_id = rfi.get("rfi_manager_id")

    responses = await asyncio.to_thread(
        rfi_tools.load_rfi_responses, project_id=project_id, rfi_id=str(rfi_id), auth=auth
    )
    rows = (responses or {}).get("responses") if isinstance(responses, dict) else (responses or [])
    rows = rows if isinstance(rows, list) else []
    human_rows = [r for r in rows if (r.get("role") or "") != "AI Review"]
    if len(human_rows) < 2:
        # Single/no-reviewer RFIs: Tool 1's adopt covers them — stay out.
        result = {"status": "skipped", "reason": f"only {len(human_rows)} human review response(s)",
                  "trigger": trigger, "composed_at": started}
        await asyncio.to_thread(_save, rfi_id, result)
        return result

    await asyncio.to_thread(_save, rfi_id, {"status": "composing", "trigger": trigger, "composed_at": started})

    # Inputs: reviewer block, manager note, AI draft, precedents, absentees
    reviewer_block = "\n".join(
        f"- {r.get('reviewer_name') or 'Reviewer'} ({r.get('role') or 'reviewer'}, "
        f"{r.get('response') or 'responded'}): {_clean(r.get('comment')) or '(no comment)'}"
        for r in human_rows
    )
    manager_note = _clean(rfi.get("official_response")) or "(none)"

    review = await asyncio.to_thread(rfi_tools.get_ai_review, rfi_id=str(rfi_id), auth=auth)
    meta = (review or {}).get("review_meta") or {}
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except (ValueError, TypeError):
            meta = {}
    ai_draft = (meta.get("suggested_response") or (review or {}).get("ai_review_text") or "(no AI draft)")[:4000]

    question = _clean(rfi.get("title", ""))
    precedents = await asyncio.to_thread(
        memory_store.search_closed_rfis,
        project_id=int(project_id), query_text=question, limit=3, exclude_rfi_id=str(rfi_id),
    )
    precedent_block = "\n".join(
        f"- {p.get('rfi_number')}: Q: {p.get('title')} → SIGNED: {p.get('official_response', '')[:300]}"
        for p in precedents
    ) or "(none found)"

    # join_mode 'any' / partial rounds: name who has not responded yet
    steps = data.get("steps") or []
    responded_names = {(r.get("reviewer_name") or "").strip().lower() for r in human_rows}
    absent = [
        s.get("assigned_name") for s in steps
        if s.get("step_type") == "approval"
        and s.get("step_key") not in ("skeleton_submitter",)
        and s.get("status") in ("active", "pending")
        and s.get("assigned_name")
        and s.get("assigned_name", "").strip().lower() not in responded_names
    ]
    absentee_note = (
        f"Note: {', '.join(absent)} has/have not responded yet — consolidate what exists and record them as absent."
        if absent else ""
    )

    llm = ChatOpenAI(model=settings.rfi_draft_model, temperature=0.4 if variation else 0,
                     max_tokens=1400, api_key=settings.openai_api_key)
    user_msg = ASSEMBLER_USER.format(
        reference=reference, title=_clean(rfi.get("title")), question=_clean(rfi.get("title")),
        reviewer_block=reviewer_block, manager_note=manager_note, ai_draft=ai_draft,
        precedent_block=precedent_block, absentee_note=absentee_note,
    )
    if variation:
        user_msg += ("\n\nThe manager asked for a fresh take: keep the same facts and positions "
                     "but use a different wording and structure than a typical first draft.")
    parsed: dict | None = None
    for attempt in range(3):
        try:
            resp = await llm.ainvoke([SystemMessage(content=ASSEMBLER_SYSTEM), HumanMessage(content=user_msg)])
            raw = re.sub(r"^```(?:json)?|```$", "", resp.content.strip(), flags=re.MULTILINE).strip()
            parsed = json.loads(raw)
            break
        except Exception as e:
            logger.warning("[ASSEMBLER] attempt %d failed: %s", attempt + 1, e)
            await asyncio.sleep(2 ** attempt)
    if not parsed:
        result = {"status": "error", "reason": "consolidation failed after 3 attempts",
                  "trigger": trigger, "composed_at": started}
        await asyncio.to_thread(_save, rfi_id, result)
        return result

    conflicts = parsed.get("conflicts") or []
    result = {
        "status": "conflict" if conflicts else "ready",
        "proposed_response": "" if conflicts else _strip_letter(parsed.get("proposed_response") or ""),
        "per_reviewer_summary": parsed.get("per_reviewer_summary") or [],
        "conflicts": conflicts,
        "confidence": parsed.get("confidence"),
        "absent": absent,
        "trigger": trigger,
        "composed_at": started,
    }
    await asyncio.to_thread(_save, rfi_id, result)

    # Tell the manager — proposal ready, or conflict escalation quoting both sides
    if manager_id:
        if conflicts:
            first = conflicts[0]
            quoted = "; ".join(f"{p.get('reviewer')}: \"{p.get('stance', '')[:120]}\"" for p in (first.get("positions") or [])[:2])
            await asyncio.to_thread(
                core_client.notify,
                recipient_user_id=int(manager_id), project_id=int(project_id), item_id=int(rfi_id),
                type_="assembler_conflict", severity="escalation",
                title=f"{reference}: reviewers disagree — proposal withheld",
                body=f"{first.get('topic', 'Conflicting positions')} — {quoted}",
                dedupe_key=f"assembler_conflict:{rfi_id}:{started[:16]}",
            )
        else:
            await asyncio.to_thread(
                core_client.notify,
                recipient_user_id=int(manager_id), project_id=int(project_id), item_id=int(rfi_id),
                type_="assembler_ready", severity="info",
                title=f"{reference}: consolidated response proposed — review & sign",
                body=f"Merged {len(human_rows)} reviewer response(s) + the AI draft."
                     + (f" Absent: {', '.join(absent)}." if absent else ""),
                dedupe_key=f"assembler_ready:{rfi_id}:{started[:16]}",
            )
    logger.info("[ASSEMBLER] %s → %s (%d reviewer rows, %d conflicts)",
                reference, result["status"], len(human_rows), len(conflicts))
    return result
