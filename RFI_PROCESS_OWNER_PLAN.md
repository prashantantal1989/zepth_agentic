# RFI Process Ownership — Analysis & Plan

> Companion to `SUBMITTAL_PROCESS_OWNER_PLAN.md`. Maps the "AI Agent Orchestration Framework v1.0"
> (written for the Submittal module) onto the **RFI module**, grounded in a verified read of both repos.
> Planning only — no code changed. Prepared 2026-08-12.
> Repos: **AI backend** = `zepth_agentic` (Document_AI, FastAPI + LangGraph). **Zepth Core** = `zepth-core-platform` (Express + Supabase server, Next.js frontend).

---

## 0. The simple version (read this first)

**The PDF's idea:** an AI "manager" owns each submittal from the day it's created until it's closed — it checks the submission instantly, plans the schedule, predicts if it'll be late, reminds and escalates people, runs the document-review AI, drafts the final response for a human to sign, and learns from every human decision. It never signs the final decision and never moves anyone's deadline.

**For RFI, we already have:** the full workflow engine (same one submittals use — statuses, ball-in-court, step deadlines, escalation sweep, audit log), a strong RFI review AI that drafts an answer with citations and confidence, and good screens (list, detail, create with AI picker).

**For RFI, we don't have:** the AI manager itself (planning, forecasting, chasing), an event system so the AI knows when an RFI changes, any way for AI output to become the real official response (it's advisory-only today), duplicate detection, a learning memory, or notifications.

**The plan, in 4 steps:**
1. **Fixes first** — secure the open RFI-AI routes, write AI results to Zepth Core instead of the old PHP API, connect the RFI's required date to workflow deadlines.
2. **Foundation (invisible)** — event outbox, durable RFI Process Owner (plan + forecast), intake checks, closed-RFI memory.
3. **Make it visible** — intake feedback, "already answered in RFI-0042" duplicate warnings, AI draft answer with one-click adopt (manager still signs), gentle reminders.
4. **Full manager** — full escalation ladder, executive digest + notifications, revision-cycle chasing, weekly agreement report that earns the AI more authority.

The rest of this document is the detailed evidence and design behind those four steps.

---

## 1. What the PDF specifies (recap of the framework)

The spec turns AI from a *feature inside the module* (on-demand review) into the **owner of the process**. Its parts:

- **Process Owner Agent** — one durable instance per item, accountable for closing it within the contractual SLA. Plans the closure path on day zero, re-forecasts on every event, chases and escalates, delegates to subgraphs, writes the closure record.
- **Intake QC** — instant deterministic completeness gate on creation/resubmission (numbering, category→workflow mapping, attachments, spec section), one LLM pass to compose the deficiency notice. Verdicts: pass / return / escalate.
- **Review Pool** — the existing specialist document-review pipeline, wrapped; gains precedent injection at input and a structured recommendation record at output.
- **Consolidation** — merges human + AI comments when a stage completes, detects cross-discipline conflicts, drafts the response sheet for a human to sign.
- **Comms Executor** — the *only* component allowed to contact a human; templates, idempotency, cooldowns, quiet hours, full audit logging.
- **Learning Store** — delta records (AI recommendation vs. human final) + pgvector precedent retrieval; weekly eval job computes agreement rates that justify authority promotions.
- **Four layers**: platform (unchanged system of record) → event bus (transactional outbox) → agent runtime (durable LangGraph, Postgres checkpointing) → learning store.
- **Authority matrix**: every action is ACT / DRAFT / RECOMMEND / ESCALATE, per project. Final disposition is HUMAN-ONLY, permanently.
- **Intervention ladder**: T−2 soft nudge → deadline-day firm nudge → +1 escalation → +3 executive digest; informational delay flags downstream; a contractor-side resubmission ladder.
- **Closure plan & forecasting**: backward pass from the SLA deadline through per-step allocated days; forecast recomputed on every event; the agent acts on the *forecast*, not the breach.
- **Hard boundaries**: never signs the final disposition, never modifies anyone's time allocation, same permission surface as a human user, every action auditable.
- **Trust ramp**: Phase 0 shadow → 1 assisted → 2 managed → 3 evidence-based authority expansion.

Nothing here is submittal-*only* in principle — but §3 below shows where RFI genuinely differs.

---

## 2. What actually exists today for RFI (verified in code)

### 2a. Zepth Core — the deterministic spine ✅ mostly exists

**The big finding: RFIs run on the SAME shared workflow engine as submittals** — `workflow_templates / workflow_instances / workflow_step_instances / workflow_actions`, with 30+ `module === 'rfis'` branches in `workflows.service.ts`. The spine the whole framework depends on is already there.

| Spec needs | RFI reality | Evidence |
|---|---|---|
| State machine / system of record | 7 seeded states: `draft → under_review → revision_required → review_complete → answered → closed → void` | `server/supabase/migrations/00063_module_status_definitions.sql:33-39` |
| Ball-in-court | Derived from active workflow steps, fallback `rfi_manager_id` | `rfis.service.ts:59-99` |
| Human-signed "disposition" | The **official response**, signed by the RFI Manager at the `official_response` step type | `workflows.service.ts:1212-1222`, `3078-3247` |
| Per-step allocated days | `deadline_days` per step (default 5) resolved at activation | `workflows.service.ts:1254-1258` |
| Escalation loop | Module-agnostic 15-min sweep + `workflow_sla_configs` + `workflow_escalation_log` | `server.ts:14-27`, `workflow-sla.service.ts:146-247` |
| Append-only audit | Shared `workflow_actions` + per-reviewer `rfi_review_responses` | `00003_platform_schema.sql:788-800`, `workflows.service.ts:1897-1921` |
| Email | `rfi_submitted` + `rfi_closed_distributed` fire; `rfi_assigned`/`rfi_responded` templates exist but are dead | `rfis.service.ts:448,654`; `email-templates/templates.ts:995,1368` |
| AI advisory table | `rfi_ai_reviews` sidecar (status, text, approval_status, review_meta JSON) | `00090_rfi_ai_reviews.sql` |

**RFI-specific gaps in the spine (these are prerequisites, see §7):**
1. **The dead zone.** `submit()` deliberately does **not** start a workflow (`rfis.service.ts:430-436`) — the RFI Manager configures the workflow when they respond. Until then the RFI has no workflow instance, so the **15-min SLA sweep cannot see it**. A submitted RFI can sit unwatched indefinitely. This is the single biggest cycle-time hole.
2. **`date_required` is not wired to anything.** Step deadlines come only from `deadline_days`; the RFI's own contractual `date_required` / `response_deadline` never feeds the workflow clock.
3. **`/api/request-for-information` (rfi-ai routes) is unauthenticated with zero input validation** (`rfi-ai.routes.ts:2-3`, mounted at `app.ts:177`) — worse than the submittal-ai twin, which at least validates with zod. Already tracked in `SECURITY_REMEDIATION_PLAN.md`.
4. **AI is a pure advisory sidecar.** Nothing reads `rfi_ai_reviews` back into the lifecycle; there is no accept path at all (submittals at least have advisory Accept/Reject).
5. Reference-doc selection lives in a JSON blob in `review_meta`; submittals graduated to a relational `submittal_reference_documents` table.

### 2b. AI backend (`zepth_agentic`) — the review brain ✅ exists, orchestration ❌ absent

The **9-node RFI review graph** (`backend/rfi_review/graph.py`, v1.3) is the RFI equivalent of the spec's "Review Pool," and in some ways it's *ahead* of the submittal one:

- Nodes: `load_rfi` → `detect_revision` → `duplicate_check` (stub) → `retrieval_planner` → `validate_plan` → `execute_retrieval` → `gap_analysis` → `assemble_and_draft` → `format_and_post`.
- It already: reads drawings via vision behind an **IFC gate** (only Issued-for-Construction docs), runs spec + code RAG, does **gap analysis on revision RFIs**, and outputs a **structured envelope** — confidence score, typed citations (DWG/SPEC/CODE with excerpts), flags, planner reasoning (`graph.py:864-900`). That's most of the spec's "structured recommendation record" already.
- It **drafts the answer** (markdown, fixed section skeleton) — for RFI, the AI's product is a draft response, not a disposition recommendation.
- Scaffolding for exactly this framework already sits in the code: the `duplicate_check` node is a stub awaiting a Qdrant closed-RFI index (`graph.py:348-357`), and `escalation_triggers` exists in state but is unused (`state.py:42`).

What's missing (same as the submittal side):
- **Write-back goes to the legacy PHP API** (`zepth_base_url` = dev2.zepth.io), not Zepth Core — via `saveAiReview` / `updateAiReviewStatus` / `addResponse` (`api_helpers.py:359-396`). The Core `rfi-ai` routes mirror these, but the graph never calls them.
- **No durability**: no checkpointer anywhere in the repo, fire-and-forget `asyncio.create_task` with an in-memory dedup dict (`routes.py:1035-1072`) — lost on restart, no retry.
- **No event consumption, no scheduler in-repo**; `ai_review_status` never gets a success write ("completed" is set Core-side on save).
- Read-only chat agents exist (`rfi`, `core_rfi`, `rfi_review` conversational) — none can write.

### 2c. Frontend — mature surfaces, advisory-only AI

- **List** (`app/rfis/page.tsx`): Ball-in-Court tab + column, overdue coloring, Overdue/Open filter chips, stat cards (incl. overdue count), board view. No days-remaining, no forecast anything.
- **Detail** (`app/rfis/[id]/page.tsx`): BIC chip, workflow timeline + visual flow graph, reviewer response panels, **official-response panel**, close + redistribute flows, PDF annotation editor.
- **AI review card** (`AiRfiReviewSection.tsx`): display-only — analysis, confidence pill, citations, IFC-gate resources, warnings. **No suggested-response adoption, no accept/reject, no annotation viewer, no pipeline panel** (all of those exist submittal-side in `AiSubmittalReviewSection.tsx:435-570`, `ReviewPipelinePanel.tsx`, `AiAnnotationViewer.tsx`).
- **Create** (`app/rfis/create/page.tsx`): rich validated form and — notably — the **AI reference picker already exists** (`AiRfiReviewReferenceCard`: RFI type, levels, spec agents) and **auto-triggers the AI review on submit**. No linked-documents picker (submittal has one), and no `is_ai_rfi_review` project flag — RFI AI is always-on.
- **App-wide**: no notification bell/feed (Header/Sidebar have dead stubs); the AI dashboard is already RFI-aware (nudge card + mixed submittal/RFI activity feed) — the natural digest anchor.

---

## 3. What changes when the framework moves from Submittal to RFI

The pattern transfers cleanly — the spec itself says it's "intentionally reusable for RFIs next." But five real differences reshape the design:

**① The product is an answer, not a verdict.**
A submittal review recommends a disposition from a closed enum (A / AAN / R&R / Rejected). An RFI review **drafts the official response** — free text answering a question. Consequences:
- The authority framing shifts: the flagship capability is **DRAFT the official response for the RFI Manager's one-click sign**, not RECOMMEND a code.
- The learning-loop delta is a **text comparison** (AI draft vs. signed official response: semantic similarity, edit distance, "manager adopted / edited / discarded"), not an enum diff. Diff categories become: adopted-verbatim / lightly-edited / rewritten / discarded / wrong-references-cited / commercial-override.
- Add a small closed classification to the structured output so *some* enum exists to eval on: `answer_type` ∈ {answerable-from-documents, needs-designer-input, needs-site-verification, cost-time-impact, duplicate}.

**② Duplicate detection is the killer intake feature.**
RFIs repeat; submittals don't. "This was answered in RFI-0042" at intake — with the prior answer attached — can close an RFI in *minutes*. The graph already has the stubbed `duplicate_check` node waiting for a Qdrant closed-RFI index, and the **learning store and the duplicate corpus are the same thing** for RFI: every closed RFI's question + signed answer, embedded per project. One index, three consumers (intake dedup, precedent injection at draft time, chat agents).

**③ The biggest stall is before the workflow starts.**
For submittals, the clock starts when the workflow does. For RFIs, `submit()` intentionally leaves workflow configuration to the RFI Manager — so the highest-value ladder rung is **chasing the RFI Manager to respond/configure**, in the window where today *nothing* is watching. The RFI Process Owner must attach its clock at `rfi.submitted` (from `date_required`), not at workflow start.
Corollary: revision cycles (`revision_required`, `revision_number`) are the RFI analog of the contractor R&R ladder, and `redistribute` after close is an RFI-only tail the closure record must capture.

**④ Consolidation consolidates reviewers into ONE signer's mouth.**
Submittal consolidation merges parallel discipline verdicts into a response sheet. RFI consolidation merges parallel reviewer step responses (`parallel_join_mode = 'all'` exists — real disagreement is possible) **plus** the AI draft into a proposed official response for the single `rfi_manager_id` signer. Conflict = reviewers giving contradictory technical answers → ESCALATE to the manager with both positions quoted.

**⑤ Cost/time impact is a first-class escalation trigger.**
RFIs carry `cost_impact` / `time_impact` flags and quantified `schedule_days` / `cost_amount`. Any RFI (or AI-detected implication) touching cost/time should: (a) run a stricter ladder, (b) be flagged in the executive digest regardless of schedule health, and (c) have its human override auto-tagged `commercial_override` in the learning store — the spec's "never learn leniency" rule maps directly.

---

## 4. RFI agent roster (adapted)

| Spec role | RFI incarnation | Status |
|---|---|---|
| **Process Owner Agent** | One durable instance per RFI, keyed to `rfi_id`. Clock anchored to `date_required` from `rfi.submitted`. Chases the manager pre-workflow, reviewers in-workflow, and the revision cycle after `revision_required`. Terminates on close; logs redistributions. | Net-new |
| **Intake QC** | Numbering (live dup-check exists on create), required-field completeness by `rfi_type` (the graph already early-stops clash RFIs missing a floor — that rule *is* intake QC, currently firing too late), attachment sanity, **duplicate/similar closed-RFI check**, question-clarity pass composing the deficiency notice. | Net-new (checks exist scattered; duplicate index is the stub) |
| **Review Pool** | The existing 9-node review graph, with: precedent injection (top-k similar closed RFIs), `answer_type` classification, and write-back moved to Core. | ✅ Exists — two changes, exactly as the spec prescribes |
| **Consolidation** | Merge reviewer step responses + AI draft → proposed official response at DRAFT authority; conflict detection across parallel reviewers → ESCALATE. | Net-new |
| **Comms Executor** | Identical to the submittal one — **build once in Core, shared by both modules**. Wraps existing email; adds cooldowns, quiet hours, idempotency, in-app feed. Revives the dead `rfi_assigned` / `rfi_responded` templates. | Net-new (shared) |
| **Learning Store** | pgvector closed-RFI corpus (question + answer + metadata + AI draft + adoption delta). Doubles as duplicate-check index and precedent source. Weekly eval: adoption rate per discipline/spec-section. | Net-new (shared infra, RFI-specific schema) |

---

## 5. RFI authority matrix (proposed defaults)

| Action | Agent | Authority |
|---|---|---|
| Validate intake (fields, numbering, attachments, floor-for-clash) | Intake QC | ACT |
| Return incomplete RFI with deficiency list | Intake QC | ACT |
| Flag probable duplicate with prior answer attached | Intake QC | DRAFT (manager confirms close-as-duplicate) |
| Compute closure plan + forecast | Process Owner | ACT (internal) |
| Nudge current holder, rungs 1–2 (incl. "manager hasn't configured workflow") | Process Owner → Comms | ACT |
| Escalate rungs 3–4 | Process Owner → Comms | ACT |
| Propose reviewer/delegate reassignment | Process Owner | DRAFT (discipline lead approves) |
| AI answer draft with citations | Review Pool | RECOMMEND → DRAFT (per-category promotion on eval evidence) |
| Consolidated official-response draft | Consolidation | DRAFT (RFI Manager signs) |
| Cross-reviewer conflict resolution | Consolidation | ESCALATE (to RFI Manager) |
| Cost/time-impact flag | Process Owner | ESCALATE (to PM/commercial) |
| **Sign the official response** | — | **HUMAN ONLY — permanent** (`rfi_manager_id`; already enforced by the engine) |
| Open revision timer after `revision_required` | Process Owner | ACT |
| Closure record (planned vs. actual, interventions, BIC history) | Process Owner | ACT |

Hard boundaries carry over verbatim: never signs the official response, never moves `date_required` or step `deadline_days`, acts only through Core APIs under a service identity, every action audit-tagged.

---

## 6. RFI event catalog

Emitted via the same transactional outbox built for submittals (one bus, `module` field):

| Event | Source | Process Owner response |
|---|---|---|
| `rfi.created` (draft) | `rfis.service.create` | Spawn instance (dormant), optionally intake-lint the draft |
| `rfi.submitted` | `submit()` | **Start the SLA clock from `date_required`**; run Intake QC; begin manager-chase ladder |
| `rfi.intake.returned` | Intake QC | Deficiency notice; hibernate awaiting fix |
| `workflow.instance.created` | `advanceManagerResponse` | Recompute plan against actual step structure |
| `workflow.step.entered` | engine | If AI-review step: invoke Review Pool with precedents. Start step clock; re-forecast |
| `review.completed` | engine | Record; re-forecast; if stage complete → Consolidation |
| `comment.added` | `rfi_comments` | Re-forecast if it signals a blocker (RFI-specific: the Q&A thread is a real signal channel) |
| `workflow.step.overrun` | SLA sweep | Advance ladder for current holder |
| `timer.daily_tick` | batch sweep | Re-forecast; evaluate ladder thresholds; digest entries |
| `official_response.issued` | `issueOfficialResponse`/workflow | If `revision_required`: open revision timer, stay alive. Else proceed to close |
| `rfi.closed` | `close()` | Delta capture (draft vs. signed answer); embed into corpus; closure record; terminate |
| `rfi.redistributed` | `redistribute()` | Append to closure record (post-closure tail) |

---

## 7. Prerequisite fixes (do these regardless of the AI layer)

1. **Authenticate + validate `/api/request-for-information`** (rfi-ai routes) — internal-secret pattern from `internal.routes.ts`, zod schemas like the submittal twin. Already in `SECURITY_REMEDIATION_PLAN.md`.
2. **Point the RFI review graph's write-backs at Zepth Core** instead of legacy PHP (`api_helpers.py` base swap + the Core routes above), and write `ai_review_status="completed"` on success (currently only Core sets it on save).
3. **Wire `date_required` into workflow deadlines** — at minimum a feasibility check at manager-configure time (Σ `deadline_days` vs. days remaining to `date_required`), flagged to the PM on day 0, not day 15. This is the spec's feasibility rule, and today the two clocks don't even touch.
4. Graduate RFI reference docs from the `review_meta` JSON blob to a relational table (mirror `submittal_reference_documents`).
5. Add the `is_ai_rfi_review` project flag (parity with `is_ai_sub_review`) so RFI AI stops being always-on.

---

## 8. Build split (what's shared vs. RFI-specific)

**Shared with the submittal build — build once, both modules ride it:**
event bus (outbox + drain worker), durable LangGraph runtime (Postgres checkpointer), agent service identity + `actor_type` tagging on `workflow_actions`, Comms Executor, in-app notification center, pgvector learning-store infra, authority-matrix + ladder config storage and settings UI, forecast/plan storage tables (add a `module` column), executive digest.

**RFI-specific (AI backend):**
- RFI Process Owner graph (plan/forecast/ladder driver, manager-chase logic, revision timer).
- RFI Intake QC subgraph (move the floor-check forward; field/attachment checks; duplicate check against the closed-RFI index; deficiency-notice composition).
- Consolidation subgraph → official-response drafter.
- Review-graph changes: precedent injection, `answer_type` in the structured output, populate the `duplicate_check` stub, use the dormant `escalation_triggers` field.
- Delta capture: AI draft vs. signed `official_response` (similarity + adoption categories).

**RFI-specific (Core):**
- Outbox emit points in `rfis.service.ts` + the RFI branches of `workflows.service.ts` (§6 catalog).
- The AI→workflow bridge for RFI: a permission-checked path from an accepted AI draft into the `official_response` flow (pre-filling `OfficialResponsePanel`, never signing).
- Closed-RFI corpus capture job on `rfi.closed`.

**RFI-specific (frontend):**
- Upgrade `AiRfiReviewSection` from display-only to a **draft-response card with one-click adopt** (copy the accept/reject machinery from `AiSubmittalReviewSection`, but "adopt into official response" instead of accept/reject).
- Forecast health chip on the RFI list + closure-forecast banner on detail (same components as submittal, `module`-agnostic).
- "Possible duplicate" intake feedback on create; deficiency feedback on submit.
- Digest: extend the already-RFI-aware AI dashboard feed into the real ranked digest.

---

## 9. Rollout (same trust ramp)

- **Phase 0 — Shadow**: bus + durable Process Owner + forecasting + intake verdicts + closed-RFI corpus, all invisible. Watch forecast accuracy and intake false-return rate; RFI adds one shadow metric — duplicate-detection precision.
- **Phase 1 — Assisted**: Intake QC live (ACT), nudges 1–2 incl. manager-chase, AI draft answer visible with citations (RECOMMEND), consolidated official-response draft (DRAFT, manager signs).
- **Phase 2 — Managed**: full ladder + digest + notification center, revision-cycle ladder, delegate proposals, duplicate-close proposals (DRAFT).
- **Phase 3 — Evidence-based expansion**: promote answer-drafting to DRAFT per category where adoption rate is high and stable; the official response stays human-signed forever.

**Success metric, adapted:** % of RFIs closed by `date_required`. Supporting: median submit→official-response time (the dead-zone metric), intake return rate, duplicate-catch rate, AI-draft adoption rate, escalations resolved before breach.

---

## Appendix — key file references

**Zepth Core (server):** `server/src/services/rfis.service.ts` (create :189, submit :409 + no-auto-workflow note :430-436, close :508, redistribute :686, issueOfficialResponse :827), `workflows.service.ts` (RFI instance branch :1063, official_response signer :1212-1222, reviewer audit rows :1897-1921, manager response :3078-3247), `workflow-sla.service.ts` (:146-247 sweep, :249 SLA config match), `server.ts:14-27` (15-min interval), `rfi-ai.routes.ts` + `rfi-ai.service.ts` (unauthenticated advisory), migrations `00002:571-642`, `00006`, `00021-00026`, `00063:33-39` (states), `00066`, `00068`, `00090` (`rfi_ai_reviews`).

**AI backend:** `backend/rfi_review/graph.py` (nodes :207-946, duplicate stub :348-357, confidence :809-816, structured note :864-900, PHP write-back :910-937), `state.py` (escalation_triggers :42), `services/rfi_review_service.py` (:27-82), `api/routes.py` (:1024-1078 trigger), `tools/api_helpers.py` (write-back helpers :359-396), `config.py` (models :49-52), `services/rfi_kpi.py`.

**Frontend:** `app/rfis/page.tsx` (BIC :832-844, overdue :845-847), `app/rfis/[id]/page.tsx` (official response :685-737/:1092-1120, AI block :2433-2452), `components/ai/AiRfiReviewSection.tsx` (display-only), `AiSubmittalReviewSection.tsx:435-570` (the accept machinery to copy), `app/rfis/create/page.tsx` (:1353-1363 AI picker, :1382-1423 auto-trigger), `AiRfiReviewReferenceCard.tsx`, `app/ai/dashboard/page.tsx` (:76-81, :160-188 RFI-aware feed).
