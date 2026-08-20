# Submittal Process Ownership — Implementation Plan

> Plain-English build plan for the "AI Agent Orchestration Framework v1.0" (submittal module).
> Planning only — no code changed. Prepared 2026-08-12, grounded in a verified read of both repos.
> Repos: **AI backend** = `zepth_agentic` (Document_AI, FastAPI + LangGraph). **Zepth Core** = `zepth-core-platform` (Express + Supabase server, Next.js frontend).

---

## 1. What we're building, in one paragraph

Today the AI is a **tool inside the submittal screen**: someone clicks "AI review," it reads the drawing and marks it up, and a human does everything else. This framework turns the AI into the **manager of each submittal** — from the moment a contractor submits, an "AI Process Owner" owns getting it approved inside the contract deadline (10–14 days). It checks the submission the instant it lands, plans a path to close on time, keeps forecasting whether it'll be late, chases the right people up an escalation ladder, runs your existing review AI as one step, drafts the consolidated response for a human to sign, and learns from every human decision. **Two lines it never crosses: it never signs the final decision, and it never moves anyone's deadline.**

The single most expensive piece — the document-review "brain" — **already exists in your code.** Most of this project is a management layer around it.

---

## 2. The core insight: what you already have vs what's new

The spec describes four layers (platform → event bus → agent runtime → learning store). Here's the honest state of each in your actual code.

### ✅ Already built — reuse as-is or with small changes

| Spec calls it | You already have | Notes |
|---|---|---|
| **L1 — the deterministic spine** (workflow state machine, system of record) | The full submittal **workflow engine**: steps, stages, parallel forks with quorum, per-step assignee (= ball-in-court), per-step deadlines, dispositions, append-only action log | This is the biggest surprise — the spine the whole framework depends on is **done**. Ball-in-court is *derived* from the active step, not stored, but it's already computed and shown. |
| **Workflow templates + config versioning** (P-config-versioning, D4) | Versioned workflow templates, a category→reviewer-chain "approval matrix," and each submittal pinned to the template version it ran under | The spec's "stamp each submittal with the mapping version" requirement is **already satisfied**. |
| **Per-step SLA / allocated days** | `review_days` per step, resolved into a real deadline on each step; plus a project-level SLA config (warning-after / escalate-after hours, escalation contact) and an escalation log | The raw material for forecasting and the nudge ladder is present. |
| **A basic escalation loop** | A background job runs every 15 minutes and flags overdue steps + logs escalations | This is a 2-rung version of the spec's 4-rung ladder — extend it, don't invent it. |
| **The Review Pool (document-review brain)** | Your Gemini-vision + spec-specialist review + PDF markup pipeline, with an advisory results table and a human Accept/Reject | The spec explicitly says this "already exists in production." Needs two tweaks (below), not a rebuild. |
| **Final disposition = human-signed** | The "respond" action already requires the signer to be the assigned reviewer, and records the disposition | The spec's hardest rule is already enforced by your existing code. |
| **Email sending** | SMTP email service + templates | The Comms Executor sits *on top* of this. |
| **Most of the UI** | Ball-in-court tab/column, days-remaining, overdue flags, workflow step list, AI review panel with Accept/Reject, annotation viewer, an AI settings hub, an AI dashboard shell | See §5 — the UI is mostly "extend," not "build." |

### 🔨 Net-new — must be built

| Spec calls it | Why it's new | Lives in |
|---|---|---|
| **Process Owner Agent** (the manager) | Nothing today plans a closure path, forecasts breach, or runs the ladder per submittal | AI backend |
| **Intake QC** (the instant completeness gate) | No pre-check today; submissions enter the workflow unvalidated | AI backend (+ small Core config) |
| **Consolidation** (auto-drafted response sheet) | Reviewers respond individually; nothing merges them into a draft or detects cross-discipline conflicts | AI backend |
| **Comms Executor** (the one place that nudges people) | Email exists, but there's no cooldown / quiet-hours / idempotency / in-app feed layer | Zepth Core (wraps existing email) |
| **Event bus** (so the AI knows the instant a submittal changes) | No outbox, no queue, no event stream today — only a 15-min polling loop | Zepth Core |
| **In-app notification center** | There is **no** notification bell/feed anywhere — greenfield | Zepth Core (backend + UI) |
| **Learning store** (memory of AI-vs-human decisions) | No vector database, no delta records — completely absent | Zepth Core (DB + jobs) |
| **The AI→workflow bridge** | Today the AI's Accept/Reject only updates an advisory table — it does **not** drive the real workflow | Zepth Core |
| **Agent identity + "done by AI" tagging** | No bot user, no way to mark an action as agent-performed | Zepth Core |
| **Authority matrix + ladder config UI** | No per-action ACT/DRAFT/RECOMMEND/ESCALATE control exists | Zepth Core frontend |
| **Closure forecast** | No forecasting math or storage; a project calendar (holidays) may also need adding | AI backend (math) + Zepth Core (storage) |

---

## 3. How the work splits across your two systems

Think of it as **brains, plumbing, and screens.**

- **AI backend (`zepth_agentic`) — the brains.** The Process Owner manager, the Intake QC gate, the Consolidation drafter, the wrapper around your existing Review Pool, the forecasting math, and composing the words of each nudge. This is where the LangGraph agents live. You already run LangGraph here (supervisor, RFI review, submittal review), so the runtime exists — it needs *durability* (so a manager can sleep for days and wake on an event) and the new graphs.

- **Zepth Core (Express + Supabase) — the plumbing and the source of truth.** Emit an event every time a submittal changes; store the closure plan, the live forecast, the authority config, and the ladder config; actually send the emails and in-app notifications; hold the audit trail and the learning store; and — importantly — be the **only** place that changes real workflow state. The AI always acts *through* Core's APIs, never around them (this is the enterprise-security answer the spec calls out).

- **Zepth Core frontend (Next.js) — the screens.** Show the forecast, the recommendations, the draft response to sign, the digest, the notifications, and the settings. Mostly extending screens you already have.

**The golden rule (from the spec):** if the AI backend is down, humans drive the submittal manually and nothing breaks. That's why Core stays the system of record and the AI only subscribes and advises.

---

## 4. Build it in the spec's four trust phases

The spec is deliberate about *not* switching everything on at once. Each phase is a shippable milestone, and each adds a slice of UI.

**Phase 0 — Shadow (AI works silently).**
Build the event bus, agent identity, the durable Process Owner, Intake QC, forecasting, and the learning-store capture — but show **nothing** to end clients. Your team watches the AI's plans/forecasts/intake verdicts against reality on an internal-only view. Exit when the forecast is trustworthy and intake almost never false-rejects.
- *UI:* an internal-only "shadow" panel (or the AI dashboard behind a flag). No client-facing change.

**Phase 1 — Assisted.**
Turn on Intake QC (auto-return incomplete submissions), gentle nudges (rungs 1–2), and make the AI's review **recommendation** visible next to the document with a one-click accept. Consolidation drafts the response sheet for a human to sign.
- *UI:* the structured recommendation card, the intake deficiency feedback, the draft-response-to-sign, and the first nudges/flags.

**Phase 2 — Managed.**
Full escalation ladder (rungs 3–4 + executive digest), the contractor-side resubmission ladder, and delegate-reassignment proposals.
- *UI:* the manager's digest, the notification center, the reassignment prompt, and the audit trail view.

**Phase 3 — Evidence-based expansion.**
Using the learning store's weekly agreement stats, promote specific review categories from "just suggest" to "draft for one-click" — per category, with client sign-off. Final disposition stays human forever.
- *UI:* the authority-matrix settings screen and the eval/agreement report.

---

## 5. UI changes — screen by screen (plain English)

This is the part you asked to focus on. For each screen: **what's there today → what to add.**

### A. Submittal list
- **Today:** Ball-in-Court tab + column, Days-remaining, Required Date, and a red **Overdue** / green **On-Time** flag.
- **Add:** a **forecast health chip** on each row — *On track / At risk / Forecast late* — with the predicted close date. The difference matters: "Overdue" means *already* late; "At risk" means the AI predicts it *will be* late while there's still time to act. Optionally a new **"At Risk"** filter/tab and a small "AI-managed" marker.

### B. Submittal detail (the main screen)
- **Today:** a workflow step list (active step literally labeled "Ball in Court," with Due Date and Response Date and a Respond button), an AI Review section with Accept/Reject, the annotation viewer with colored mark-ups, per-reviewer responses, and revision history.
- **Add:**
  1. A **closure-forecast banner** at the top: on-track / at-risk / forecast-breach, the forecast close date vs the contract deadline, and how much slack ("float") is left.
  2. On each workflow step, a small **nudge/escalation status** ("reminded," "escalated to lead") and the live countdown.
  3. Upgrade the AI Review card into a **structured recommendation**: a suggested disposition (a real code, not just free text), the reasoning, the **code clauses cited**, and a confidence indicator — reusing the nicer layout your **RFI** review panel already has. Keep Accept/Reject, but frame it as the human's **one-click sign** for items the AI is allowed to draft.
  4. A **consolidated draft response** card once all reviews are in — the merged comments the consultant signs. If disciplines disagree (e.g. one approves, one rejects), show a **conflict flag** for a human to resolve.
  5. An **audit strip** showing agent-performed actions inline, clearly tagged **"done by AI"** with its reasoning.

### C. Create / Resubmit
- **Today:** the reference-picker (choose which spec-specialist agents and reference docs to use) already exists on Create.
- **Add:** the **intake deficiency feedback** — when Intake QC returns a submission, the contractor immediately sees the checklist of what's missing (wrong numbering, missing attachment, invalid spec section), instead of finding out days later.

### D. Notification center (greenfield — nothing exists today)
- **Add:** a **bell + drawer** for nudges, flags, and "decision needed" items, mounted app-wide. This is the human-facing end of the Comms Executor. Needs a new in-app notification feed behind it (backend, §6).

### E. Manager's digest (extend the existing AI dashboard)
- **Today:** an AI dashboard shell with KPI cards, but its "nudges" are hardcoded and its history page is mock data.
- **Add:** the real **executive digest** — submittals at risk with forecast dates, who's blocking, and decisions needed, **ranked by risk**. This is the spec's "one artifact" executive surface. Replace the hardcoded/mock content with live data.

### F. Delegate reassignment
- **Add:** a small **"reviewer is out of office — hand to their backup?"** prompt that a discipline lead approves in one click. The AI *proposes*; it never auto-moves the work.

### G. AI settings (extend the existing settings hub)
- **Today:** a clean, reusable tabbed settings area (per-project save/load), with a greyed-out "Scheduled Runs" section.
- **Add:** an **Authority Matrix** page — for each action, choose *do automatically / draft for one-click / just suggest / just escalate* — plus **ladder config** (nudge timings, who gets escalated to, quiet hours). And a **trust-phase switch** per project (shadow / assisted / managed) that controls how much AI output is visible and live.

---

## 6. Backend build in Zepth Core — plain English

The plumbing that makes the manager possible. All of it keeps Core as the system of record.

1. **Event bus.** When a submittal changes (created, intake passed/returned, step entered, review completed, comment added, step overran, disposition signed, resubmitted, closed), write a row to a new **outbox** table in the same database transaction, and have a small **worker** hand those events to the AI backend. You already have a 15-minute background loop to build the daily "tick" on; the outbox + worker is the net-new part. Start simple (database-native, no new broker) per the spec's own recommendation.

2. **Forecast & plan storage.** New tables to hold each submittal's closure plan and its latest forecast (on-track / at-risk / breach + predicted date), so the UI can just read them. The AI backend computes; Core stores and serves.

3. **Comms Executor.** A service that wraps your existing email with **cooldowns, quiet hours, idempotency keys, and per-project tone**, writes to the new in-app notification feed, and logs every message to the audit trail. This is the *only* thing allowed to contact a human, so five agents can't spam one reviewer.

4. **In-app notification feed.** A new table + API + the bell UI (§5D). Today's "notifications" table is only an email send-log — the user-facing feed is new.

5. **Agent identity + "done by AI" tagging.** A dedicated service/bot identity so the AI acts *through* the normal APIs with role-scoped permissions, plus an **actor flag** on the action log so every agent action is visibly tagged and auditable. (Your action log already records *who* did something; it just can't yet say "an agent did this.")

6. **Learning store.** Turn on the vector database (pgvector — currently absent), add a **delta table** that pairs each AI recommendation with the human's final decision, a **capture job** on closure, and a **weekly eval job** for agreement rates. Precedent lookups read from here at review time.

7. **The AI→workflow bridge (important).** Today, accepting an AI review only updates an advisory table — it does **not** advance the real workflow. To let the AI *act* (return an intake, post a recommendation, draft a response), add a safe, permission-checked path from the AI layer into the existing "respond/transition" logic, gated by the authority matrix. This bridge is the difference between "AI that comments" and "AI that owns the process."

---

## 7. AI backend build in `zepth_agentic` — plain English

The brains. Your LangGraph runtime already exists; these are the new graphs plus durability.

1. **Durable Process Owner Agent.** One long-lived manager per submittal that sleeps between events and wakes when the event bus delivers one. On day zero it computes the closure plan (work backward from the deadline through the step allocations, account for holidays); on every event it re-forecasts; when a step is drifting late it advances the nudge ladder (by asking the Comms Executor, never emailing directly). It never reviews documents, never moves allocations, never signs.

2. **Intake QC subgraph.** Runs the instant a submittal (or resubmission) arrives: deterministic checks (numbering vs register, category→template mapping, attachments complete, spec section valid) plus one AI pass to write a clear deficiency notice. Returns pass / return-with-reasons / escalate.

3. **Wrap the existing Review Pool** (your Gemini + specialist review). Two changes only: **feed it relevant past decisions** ("on this project, for this spec section, the engineer accepted a similar deviation") before it reviews, and have it **output a structured recommendation** (disposition + reasoning + clauses cited + confidence) instead of only free-text — so the UI can show it cleanly and the learning store can compare it to the human outcome.

4. **Consolidation subgraph.** When all of a stage's reviews are in, merge the human + AI comments, detect cross-discipline conflicts, and draft the response sheet at "draft" authority for a human to sign.

5. **Comms message composition.** The Process Owner composes *what* a nudge should say; the Comms Executor in Core decides *whether/when* to send it and actually sends it.

6. **Learning retrieval + eval.** At review time, fetch the top similar past decisions for this project + spec section and inject them into the specialist. Weekly, compute agreement rates to feed the authority-promotion decision.

---

## 8. The authority matrix (how much the AI is allowed to do)

Every AI action gets one of four levels, configurable per project (this is the settings screen in §5G):

- **Do automatically** (e.g. validate intake, send routine nudges, open the resubmission timer) — the AI acts, and it's logged.
- **Draft for one-click** (e.g. the consolidated response, a delegate reassignment) — the AI produces it, a human approves in one click.
- **Just suggest** (e.g. the specialist's document-review recommendation) — the AI proposes, the human decides.
- **Just escalate** (e.g. no-template exceptions, unresolved conflicts) — the AI detects and routes to the right human.

**The final disposition (Approved / Approved-as-Noted / Revise & Resubmit / Rejected) is always human-signed and never moves off that level.** Categories get promoted from "suggest" to "draft" only when the weekly eval proves the AI agrees with your engineers, and only with client sign-off.

---

## 9. Open decisions (the spec's D1–D7, answered against your actual stack)

- **D1 — event delivery:** use your database's own mechanism (outbox table + worker) to start; you have no broker today and the spec agrees you don't need one yet.
- **D2 — daily tick:** one batch sweep per project — you already have a 15-minute sweep to extend, rather than per-submittal timers.
- **D3 — reviewer-load signal for forecasting:** module-scoped load (open submittal items in someone's court) is available today; platform-wide is a later upgrade.
- **D4 — escalation contacts:** you already have a per-step SLA/escalation-contact config to build the per-step ladder on.
- **D5 — digest delivery:** you have both email and (soon) the in-app feed — default to in-app, offer email.
- **D6 — where recommendations render + the one-click sign flow:** your submittal detail page already has the Accept/Reject slot; the RFI panel is the richer template to copy. This is mostly a design task.
- **D7 — confidence floor (don't show a shaky recommendation):** align with your existing review-pipeline thresholds; the structured output (§7.3) gives you the confidence value to gate on.

---

## 10. Suggested sequence

1. **Foundations (Phase 0):** event bus + agent identity + durable Process Owner + Intake QC + forecasting + learning-store capture. All invisible to clients.
2. **Make it visible (Phase 1):** structured recommendation card + intake feedback + draft-response-to-sign + rungs 1–2 nudges + the AI→workflow bridge.
3. **Make it manage (Phase 2):** full ladder + notification center + manager's digest + delegate proposals + audit view + contractor-side resubmission ladder.
4. **Let it earn trust (Phase 3):** authority-matrix settings + weekly eval report + per-category promotions.

Because the spine, templates, SLA engine, review brain, and most of the UI already exist, the heavy *new* lifting concentrates in four places: the **event bus**, the **Process Owner + forecasting**, the **learning store**, and the **AI→workflow bridge**. Everything else is extension.

---

## Appendix — technical mapping (for the devs; the body above stays plain-English)

Reuse (Zepth Core): workflow engine (`workflow_templates/steps/edges/instances/step_instances/actions`, `workflow_sequential_steps.review_days`), submittal state machine (`server/src/services/submittals.service.ts` `submit()`/`respond()`, disposition codes 1–6, positive/negative routing), template versioning (`workflow_template_versions`, instance `template_version`), SLA engine (`workflow_sla_configs`, `workflow_escalation_log`, `workflow-sla.service.ts checkOverdueSteps`, the 15-min `setInterval` in `server/src/server.ts`), email (`server/src/services/email.service.ts`), advisory AI tables (`submittal_ai_reviews`, `submittal_reference_documents`).

Reuse (AI backend): LangGraph runtime + existing submittal review (ReAct agent + `submittal_review_service.py`, Gemini vision, anchor annotation), spec-specialist RAG agents (mechanical/electrical/architectural/structure/landscape), scheduling scaffolding.

Reuse (frontend): `src/app/submittals/page.tsx` (BIC tab/column, days-remaining, overdue flag), `src/app/submittals/[id]/page.tsx` (workflow step list, Respond), `components/ai/AiSubmittalReviewSection.tsx` (Accept/Reject), `AiAnnotationViewer.tsx` (markup), `AiRfiReviewSection.tsx` (richer template), `ReviewPipelinePanel.tsx` (show-your-work), the `ai/settings/*` tabbed save/load pattern, `ai/dashboard`.

Build (Zepth Core): outbox table + drain worker; closure-plan + forecast tables; Comms Executor service (cooldown/quiet-hours/idempotency on top of `email.service.ts`); in-app notification feed (table + API + bell); pgvector + delta table + capture/eval jobs; agent service identity + `actor_type`/agent flag on `workflow_actions`; the AI→`respond()` bridge gated by authority config; **authenticate the currently-open `/api/submittal` + `/api/ai/chat` callback routes** (they're unauthenticated today — fold in the internal-secret pattern from `internal.routes.ts`).

Build (AI backend): durable Process Owner orchestrator (Postgres-checkpointed, one per submittal) with backward-pass planner + forecaster + ladder driver; Intake QC subgraph; Consolidation subgraph; precedent-injection + structured-output changes to the Review Pool; comms-composition; precedent-retrieval + weekly eval job.

Build (frontend): forecast health chip (list + detail banner); structured recommendation card + one-click sign; consolidated-response sign card + conflict flag; intake deficiency feedback; notification center; live manager's digest; delegate-reassignment prompt; authority-matrix + ladder settings pages; trust-phase switch; agent-tagged audit strip.
