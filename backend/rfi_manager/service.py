"""Tool 5 — the Manager: one AI process owner per RFI.

Born at submission, gone at closure; its only job is this RFI answered before
the required date. Design rules (from the team plan's pointers):
- It acts on predictions, not breaches: "at this pace closure lands late"
  triggers action today, aimed only at the branch that is blocking.
- It watches the gap nothing else watches: before the RFI Manager responds
  there is no workflow at all — the dead-zone chase covers that window.
- Escalation is a ladder: reminder → deadline-day → lead → executive digest.
  One rung at a time, every send logged, everything through the Messenger.
- Hard limits: never reviews documents, never writes answers, never moves a
  deadline, never reassigns, never messages directly (Messenger only).
- Repeats are normal (event + tick can both fire): every handler is
  idempotent — the ladder dict and the Messenger's dedupe keys both guard.
- It ends with an evidence file: planned vs actual per step, who held the
  ball and for how long, every reminder and escalation.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta
from typing import Any

from backend.config import get_settings
from backend.rfi_manager import core_client

logger = logging.getLogger(__name__)

SKELETON_KEYS = {"skeleton_start", "skeleton_submitter", "skeleton_manager", "skeleton_end"}


def _parse_date(value: Any) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError):
        return None


def _rungs(csv: str) -> list[int]:
    out = []
    for part in str(csv).split(","):
        part = part.strip()
        if part:
            try:
                out.append(int(part))
            except ValueError:
                pass
    return out


def _approval_steps(steps: list[dict]) -> list[dict]:
    return [
        s for s in steps
        if s.get("step_type") == "approval" and s.get("step_key") not in SKELETON_KEYS
    ]


def _build_plan(steps: list[dict], default_days: int, fallback_start: date | None = None) -> list[dict]:
    """Live plan snapshot — one entry per review step, with its clock.

    Template steps often carry no assigned_at stamp — their clock falls back
    to the workflow's start date, so due dates (and the ladder) still run.
    """
    plan = []
    for s in _approval_steps(steps):
        cfg = s.get("config_snapshot") or {}
        try:
            days = int(cfg.get("deadline_days") or 0)
        except (ValueError, TypeError):
            days = 0
        days = days if days > 0 else default_days
        started = _parse_date(s.get("assigned_at")) or (fallback_start if s.get("status") == "active" else None)
        due = (started + timedelta(days=days)).isoformat() if (started and s.get("status") == "active") else None
        plan.append({
            "step_id": s.get("id"),
            "step_key": s.get("step_key"),
            "label": cfg.get("label") or s.get("step_key"),
            "status": s.get("status"),
            "assigned_to": s.get("assigned_to"),
            "assigned_name": s.get("assigned_name") or "",
            "stage_order": s.get("stage_order") or 1,
            "deadline_days": days,
            "started_at": s.get("assigned_at"),
            "acted_at": s.get("acted_at"),
            "due_date": due,
        })
    return plan


def _forecast(plan: list[dict]) -> date | None:
    """Predicted closure at the current pace: remaining stages in sequence,
    parallel branches inside a stage take the longest branch."""
    today = date.today()
    remaining_by_stage: dict[int, int] = {}
    for p in plan:
        if p["status"] in ("completed", "skipped"):
            continue
        stage = int(p["stage_order"])
        if p["status"] == "active" and p["due_date"]:
            due = _parse_date(p["due_date"])
            days_left = max(0, (due - today).days) if due else p["deadline_days"]
        else:
            days_left = p["deadline_days"]
        remaining_by_stage[stage] = max(remaining_by_stage.get(stage, 0), days_left)
    if not remaining_by_stage:
        return None
    return today + timedelta(days=sum(remaining_by_stage.values()))


def _blocking(plan: list[dict]) -> str:
    """The active step with the earliest due date — pressure lands only here."""
    active = [p for p in plan if p["status"] == "active" and p["due_date"]]
    if not active:
        return ""
    p = min(active, key=lambda x: x["due_date"])
    return f"{p['label']}{f' ({p['assigned_name']})' if p['assigned_name'] else ''}"


def _health(phase: str, forecast: date | None, date_required: date | None, submitted: date | None) -> str:
    today = date.today()
    if phase in ("answered", "closed"):
        return "on_track"
    if date_required:
        if date_required < today:
            return "late"
        if forecast and forecast > date_required:
            return "late"
        if forecast and (date_required - forecast).days <= 1:
            return "at_risk"
        if phase == "dead_zone" and submitted and (today - submitted).days >= 2 and (date_required - today).days <= 7:
            return "at_risk"
    return "on_track"


def _closure_record(rfi: dict, plan: list[dict], interventions: list[dict], submitted: date | None) -> dict:
    """The evidence file: planned vs actual, ball-holder durations, every send."""
    closed_at = _parse_date(rfi.get("closed_at")) or date.today()
    date_required = _parse_date(rfi.get("date_required"))
    holders = []
    for p in plan:
        started, acted = _parse_date(p.get("started_at")), _parse_date(p.get("acted_at"))
        holders.append({
            "step": p["label"],
            "holder": p["assigned_name"] or p["assigned_to"],
            "planned_days": p["deadline_days"],
            "actual_days": (acted - started).days if (started and acted) else None,
            "status": p["status"],
        })
    return {
        "closed_at": closed_at.isoformat(),
        "date_required": date_required.isoformat() if date_required else None,
        "met_required_date": bool(date_required and closed_at <= date_required),
        "submitted_at": submitted.isoformat() if submitted else None,
        "total_days": (closed_at - submitted).days if submitted else None,
        "steps": holders,
        "interventions": interventions,
        "intervention_count": len(interventions),
    }


async def _send(sends: list[dict], ladder: dict, interventions: list[dict]) -> None:
    """One rung at a time; the ladder dict + Messenger dedupe both guard repeats."""
    for s in sends:
        key = s["ladder_key"]
        if key in ladder:
            continue
        ok = await asyncio.to_thread(
            core_client.notify,
            recipient_user_id=s["recipient"],
            project_id=s.get("project_id"),
            item_id=s["rfi_id"],
            type_=s["type"],
            severity=s["severity"],
            title=s["title"],
            body=s.get("body", ""),
            dedupe_key=f"rfi_mgr:{s['rfi_id']}:{key}",
        )
        ladder[key] = datetime.utcnow().isoformat()
        interventions.append({
            "at": ladder[key],
            "rung": key,
            "recipient": s["recipient"],
            "title": s["title"],
            "delivered": bool(ok),
        })
        logger.info("[RFI-MANAGER] rung %s for RFI %s → user %s (%s)",
                    key, s["rfi_id"], s["recipient"], "sent" if ok else "send failed")


async def recompute(rfi_id: str | int) -> dict | None:
    """The whole manager for one RFI: plan → forecast → health → ladder → state."""
    settings = get_settings()
    data = await asyncio.to_thread(core_client.get_manager_data, rfi_id)
    if not data:
        return None
    rfi = data.get("rfi") or {}
    instance = data.get("instance")
    steps = data.get("steps") or []
    rid = int(rfi.get("id"))
    project_id = rfi.get("project_id")
    manager_id = rfi.get("rfi_manager_id")
    ref = rfi.get("reference_id") or f"RFI {rid}"

    prev = await asyncio.to_thread(core_client.get_state, rfi_id) or {}
    ladder: dict = prev.get("ladder") or {}
    interventions: list = prev.get("interventions") or []

    today = date.today()
    submitted = _parse_date(rfi.get("submission_date"))
    date_required = _parse_date(rfi.get("date_required"))
    is_closed = rfi.get("status") == "closed"
    instance_active = bool(instance and instance.get("status") == "active")

    instance_started = _parse_date((instance or {}).get("started_at") or (instance or {}).get("created_at"))
    plan = _build_plan(steps, settings.rfi_step_default_days, instance_started)
    review_running = any(p["status"] == "active" for p in plan)

    # Key on STEP state, not rfis.status. Two platform quirks matter here:
    # (1) a workflow can be 'active' while every reviewer step is still pending
    # (ball with the manager); (2) rfis.status is stamped 'answered' AT ASSIGN
    # time — so an active review MUST outrank 'answered', or the step ladder
    # would never fire on the standard flow.
    if is_closed:
        phase = "closed"
    elif instance_active and review_running:
        phase = "in_review"
    elif rfi.get("status") == "revision_required":
        phase = "revision"
    elif rfi.get("status") == "answered":
        phase = "answered"
    elif instance:
        phase = "configured"
    else:
        phase = "dead_zone"

    forecast = _forecast(plan) if instance else None
    health = _health(phase, forecast, date_required, submitted)
    blocking = (
        _blocking(plan) if phase == "in_review"
        else "RFI Manager (response pending)" if phase in ("dead_zone", "configured")
        else ""
    )
    commercial = (rfi.get("cost_impact") not in (None, "", "no_change")
                  or rfi.get("time_impact") not in (None, "", "no_change"))

    # ── The ladders (facts to holders, names to leaders; blocking branch only) ──
    # The manager-chase covers the whole pre-review window: no workflow at all
    # (dead zone) AND workflow built but reviewers never sent in (configured).
    def _highest_unsent(prefix: str, eligible: list[int]) -> int | None:
        """One rung at a time, even on catch-up: only the HIGHEST eligible rung
        sends; lower ones are superseded, and anything ≤ an already-sent rung
        never re-fires."""
        if not eligible:
            return None
        top = max(eligible)
        sent = [int(k[len(prefix):]) for k in ladder if k.startswith(prefix) and k[len(prefix):].isdigit()]
        if sent and max(sent) >= top + 1:
            return None
        return top

    sends: list[dict] = []
    if phase in ("dead_zone", "configured") and rfi.get("status") == "under_review" and submitted and manager_id:
        days_in = (today - submitted).days
        dz = _rungs(settings.rfi_deadzone_rungs_days)
        labels = [
            ("info", f"{ref} has no review workflow yet — submitted {days_in} day(s) ago"),
            ("reminder", f"{ref} is still waiting for reviewers — {days_in} day(s) in your court"),
            ("escalation", f"{ref} unconfigured for {days_in} day(s)"
                           + (f" — required date {date_required} at risk" if date_required else "")),
        ]
        top = _highest_unsent("dz", [i for i, t in enumerate(dz[:3]) if days_in >= t])
        if top is not None:
            sev, title = labels[top]
            sends.append({
                "ladder_key": f"dz{top + 1}", "recipient": int(manager_id), "project_id": project_id,
                "rfi_id": rid, "type": "rfi_manager_chase", "severity": sev, "title": title,
                "body": rfi.get("title") or "",
            })

    # Revision timer: the official response asked for a revision — now the
    # clock runs on the CONTRACTOR. Same ladder cadence, aimed at the raiser.
    if phase == "revision" and manager_id:
        rev_anchor = _parse_date(rfi.get("official_response_at")) or submitted
        if rev_anchor:
            days_in = (today - rev_anchor).days
            dz = _rungs(settings.rfi_deadzone_rungs_days)
            recipient = int(rfi.get("created_by") or manager_id)
            top = _highest_unsent("rv", [i for i, t in enumerate(dz[:3]) if days_in >= t])
            if top is not None:
                sends.append({
                    "ladder_key": f"rv{top + 1}",
                    "recipient": recipient if top < 2 else int(manager_id),
                    "project_id": project_id, "rfi_id": rid, "type": "rfi_revision_chase",
                    "severity": "info" if top == 0 else ("reminder" if top == 1 else "escalation"),
                    "title": f"{ref}: revision requested {days_in} day(s) ago — resubmission pending",
                    "body": rfi.get("title") or "",
                })

    if phase == "in_review":
        offsets = _rungs(settings.rfi_step_rungs_days)
        blocking_label = blocking
        for p in plan:
            if p["status"] != "active" or not p["due_date"]:
                continue
            due = _parse_date(p["due_date"])
            days_past = (today - due).days  # negative = before due
            holder = p.get("assigned_to")
            is_blocking = f"{p['label']}{f' ({p['assigned_name']})' if p['assigned_name'] else ''}" == blocking_label
            holder_name = f"{p['label']}{f' ({p['assigned_name']})' if p['assigned_name'] else ''}"
            rungs_def = [
                # (recipient, type, severity, title) — r1/r2 facts to the holder,
                # r3/r4 names to the leader (blocking branch only)
                (holder, "rfi_step_reminder", "reminder",
                 f"Your review of {ref} is due {due.isoformat()}"),
                (holder, "rfi_step_reminder", "escalation" if commercial else "reminder",
                 f"Your review of {ref} is due today" if days_past == 0
                 else f"Your review of {ref} is {max(days_past, 0)} day(s) past due"),
                (manager_id if is_blocking else None, "rfi_step_escalation", "escalation",
                 f"{holder_name} is {days_past} day(s) past its review deadline on {ref}"),
                (manager_id if is_blocking else None, "rfi_step_escalation", "escalation",
                 f"{ref} blocked {days_past} day(s) past {p['label']}'s deadline — executive attention"),
            ]
            eligible = [
                i for i, off in enumerate(offsets[:4])
                if days_past >= off and rungs_def[i][0]
            ]
            prefix = f"step{p['step_id']}:r"
            top = _highest_unsent(prefix, eligible)
            if top is not None:
                recipient, type_, sev, title = rungs_def[top]
                sends.append({
                    "ladder_key": f"{prefix}{top + 1}", "recipient": int(recipient), "project_id": project_id,
                    "rfi_id": rid, "type": type_, "severity": sev, "title": title,
                    "body": p["label"] if type_ == "rfi_step_reminder" else (rfi.get("title") or ""),
                })

    await _send(sends, ladder, interventions)

    patch: dict = {
        "project_id": project_id,
        "status": "closed" if is_closed else "active",
        "phase": phase,
        "submitted_at": submitted.isoformat() if submitted else None,
        "date_required": date_required.isoformat() if date_required else None,
        "plan": plan,
        "forecast_date": forecast.isoformat() if forecast else None,
        "health": health,
        "blocking": blocking,
        "ladder": ladder,
        "interventions": interventions[-100:],
    }
    if is_closed and not prev.get("closure_record"):
        patch["closure_record"] = _closure_record(rfi, plan, interventions, submitted)
        logger.info("[RFI-MANAGER] closure record written for %s — manager terminates", ref)
    await asyncio.to_thread(core_client.upsert_state, rfi_id, patch)
    return patch


async def handle_event(event: str, rfi_id: str, project_id: int = 0, **_: Any) -> None:
    """Event-driven wake-up: a signal, not an action — recompute is idempotent."""
    logger.info("[RFI-MANAGER] event %s for RFI %s", event, rfi_id)
    try:
        await recompute(rfi_id)
        if event == "review.completed":
            # Tool 6: all reviewers responded — the Assembler consolidates
            from backend.rfi_assembler.service import compose
            await compose(str(rfi_id), project_id, trigger="review_completed")
    except Exception as e:
        logger.exception("[RFI-MANAGER] event %s failed for RFI %s: %s", event, rfi_id, e)


async def tick() -> None:
    """The 15-minute safety net: bootstraps missing states (pre-Tool-5 RFIs,
    lost pings) and advances time-based rungs. Events remain the real trigger."""
    try:
        missing = await asyncio.to_thread(core_client.bootstrap_missing)
        actives = await asyncio.to_thread(core_client.list_active_states)
        targets = [str(m["id"]) for m in missing] + [str(a["rfi_id"]) for a in actives]
        if not targets:
            return
        logger.info("[RFI-MANAGER] tick: %d missing + %d active state(s)", len(missing), len(actives))
        for rfi_id in targets:
            await recompute(rfi_id)
    except Exception as e:
        logger.exception("[RFI-MANAGER] tick failed: %s", e)
