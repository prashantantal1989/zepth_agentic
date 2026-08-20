# RFI Process Owner — Tool-by-Tool Implementation Planner (v2)

> Prepared 2026-08-14, **v2** — rebuilt against the updated team PDF (`RFI_Process_Ownership_AI_Agent_Plan.pdf`,
> section 6 diagram + feature map changed today). Companion to `RFI_PROCESS_OWNER_PLAN.md` (analysis & design).
> Grounded in two adversarially-verified code runs on 2026-08-14 (18 agents over both repos in the morning,
> 11 agents on the new diagram seams after the PDF update). Both repos unchanged between runs.
>
> **Repos:** AI backend = `zepth_agentic` (FastAPI + LangGraph, branch `satyam_develop`).
> Zepth Core = `zepth-core-platform` (Express + Supabase `server/`, Next.js `src/`, branch `develop_satyam`).
>
> **Build loop (agreed):** build one tool → manual test by the team → next tool. Every tool section ends
> with its manual test checklist.

---

## 1. What the updated PDF changes (section 6 diagram, v2)

The updated 6.2 whole-system picture + 6.3 feature map move two things and confirm the rest:

| Diagram statement (new) | Design consequence |
|---|---|
| **The Drafter "takes over once the manager submits the RFI into review"** — no longer at the Submitter step | The auto-trigger MOVES from the create page (today: fired at contractor submit) to the server-side moment reviewer steps activate. No reviewers configured → no auto-review (manual button remains). |
| **The Gatekeeper runs at BOTH the Submitter step and the RFI Manager step** — "the same completeness and duplicate checks run again before the RFI moves into review" | Two checkpoints: #1 inside `rfis.submit()`, #2 inside `createInstance()` when the manager builds the review workflow. |
| AI Manager born at Submitter (clock from required date); **day-0 warning at the Manager step** "as the manager builds the review structure"; Messenger chases the idle manager step | Feasibility math runs in the same `createInstance` seam as Gatekeeper checkpoint #2; the dead-zone chase ladder starts at submission. |
| Adopt = one-click on the Drafter's in-review draft + the Assembler's merged draft at close & distribute; signing HUMAN ONLY; Memory stores Q+A at close | Unchanged from v1 plan. |

**Build order (unchanged from v1, dependencies still hold):**

| # | Tool | Status | Estimate |
|---|------|--------|----------|
| 1 | **The Drafter** — complete it (+ move its trigger) | ✅ Live | ~2 d |
| 2 | **The Memory** | ✗ New | ~0.5–1 d |
| 3 | **The Gatekeeper** — now TWO checkpoints | ✗ New | ~1 d |
| 4 | **The Messenger** (+ bell + per-project switch) | ✗ New | ~1 d |
| 5 | **The Manager** | ✗ New | ~1.5–2 d |
| 6 | **The Assembler** | ✗ New | ~0.5–1 d |

Why this order: Gatekeeper's duplicate detection needs Memory's closed-RFI index (the `duplicate_check`
stub waits for exactly that); Manager's ladder needs Messenger to deliver; Memory-early honors the PDF's
"build capture early"; adopt ships first (PDF: "ship it first").

---

## 2. Verified code map of the new seams (what the second analysis run established)

**"Manager submits the RFI into review" in code.** The manager's *Save Reviewers* click
(`ConfigApproversPanel.handleSave`, `src/app/rfis/[id]/page.tsx:448-500`) fires four calls:
`/workflows/instances/reset` → `/instances/create` → `/instances/assign-approvers` →
`/actions/manager-response`. After `createInstance` all reviewer steps are still **pending** (only
`skeleton_manager` is active, `workflows.service.ts:1063-1076`). Reviewer steps first activate inside
`advanceManagerResponse` via `advanceWorkflow(... 'Approve')` at `workflows.service.ts:3190`. Review
never starts on the no-reviewer path (`:3221-3244`, `hasApprovalSteps=false` — completes the whole
workflow with no activation).

⚠️ **"Review begins" has TWO live entry points, not one**: `advanceManagerResponse` (the panel + the
OfficialResponsePanel path) **and** `performAction`'s `complete_response` branch
(`workflows.service.ts:2025-2135`, activates reviewers at `:2078`/`:2123`, live at
`POST /workflows/actions/perform`). Both must fire the Drafter. (Mid-review mutations — dynamic-step
activation `:3193-3200`, next-in-chain `:1999`, Add-Reviewer `:3316-3380` — are NOT review-start; the
Drafter has already run by then; they matter to the Manager's forecasting instead.)

**Gatekeeper checkpoint 2 + day-0 feasibility seam**: `createInstance`, in the `module==='rfis'` gap at
~`:994` — after `resolveTemplateGraph(:973)` (chosen steps + `config.deadline_days` in memory; sequential
templates normalize `review_days` at `:148`) and before the instance insert (`:996`). The rfi row is one
extendable select away (`:1064` pattern); a `{status:'error'}` return already hard-stops the manager UI
(`page.tsx:465`). Cumulative-deadline precedent exists at `:1543-1552`.

**Bugs found in these exact seams (must fix, folded into Tools 1/3):**
1. **Core `/request-for-information/details` selects columns that don't exist** — `spec_section,
   drawing_refs` (`rfi-ai.routes.ts:115`); real columns are `specification_section` /
   `drawing_reference` (no migration creates the aliases). The whole select errors → 404 → Python's
   `get_rfi_detail` returns `{}` → reviews run with **empty title/description** unless the deployed DB
   has out-of-band columns. Verify against the live DB; fix = alias in the select.
2. **`load_rfi` can't read the Core shape at all**: it only reads legacy-PHP keys (`form_fields`,
   `dc_discipline`, `rfi_list`), and Core's detail handler returns `data: [row]` — a **list**, which
   `graph.py:230` discards (`data = detail if isinstance(detail, dict) else {}`). Under Core, the review
   currently survives only on the trigger's form payload. A Core-shape normalization + flat-key fallback
   in `load_rfi` (`graph.py:230-252`) is the precondition for any form-less server-side trigger.
3. **`ConfigApproversPanel` has a latent `ReferenceError`** — it calls `setSnack` (`:465,:495,:498`)
   which is declared inside the page component (`:765`), out of scope; ships only because
   `next.config.ts` ignores TS/ESLint errors. Fix (pass a callback prop) before adding checkpoint-2
   banner logic there.
4. **Destructive reset-before-create**: the panel deletes any existing instance (`reset`, `:454`) before
   `create` (`:461`) — if checkpoint 2 rejects a RE-configuration, the RFI is left with no workflow.
   Move the reset behind the gate (server-side) or gate before reset.
5. **`advanceManagerResponse` always stamps `rfis.official_response` + `status='answered'`**
   (`:3204-3210`) — even when the "response" is just *Assigned to reviewers*. Pre-existing quirk the
   team should see: it makes `answered` ambiguous and touches the same fields the adopt flow writes.

**Picker-context persistence (needed once the trigger moves):**
- `rfi_type`, `floors_selected`, `specification_section`, `drawing_reference`, `discipline_id` — already
  persisted on the rfi row at create (`buildPayload`, `create/page.tsx:877-900`). Recoverable via
  `/details` once bug #1 is fixed and `load_rfi` reads flat keys (bug #2).
- `selected_rag_agents` — **persisted nowhere at create time** (only in the fire-and-forget trigger
  payload; post-hoc into `review_meta` at review completion, useless if the review never ran). Needs a
  create-time home: new `rfis.selected_rag_agents JSONB` column (mirror the `00026` pattern), returned by
  `/details`. (Do NOT reuse `save-ai-review-docs`: it force-sets `ai_review_status='pending'` — every
  viewer would see a fake perpetual "Processing" card — and both it and `saveAiReview` clobber
  `review_meta` wholesale.)
- `ai_ref_doc_ids` — **already solved on the develop branches, unmerged locally**: Core `ca3b33b` sends
  it from the create page; zepth_agentic `8030845` (branch `origin/development`) adds it to
  `RFIReviewTriggerRequest` and forwards it. Branch sync closes this; separately, the graph still skips
  ingesting ai-review-docs (`ai_ref_doc_texts=[]`, `graph.py:273,307`) — light that up when the docs
  matter. (Registry docs already reach the review as attachments, so only the "this is a spec reference"
  labeling is lost today.)
- The create-page auto-trigger block (`create/page.tsx:1398-1411`) has **zero dependents** — removal is a
  pure deletion.
- Second submit path with no create-page context: a draft submitted from the **detail page**
  (`[id]/page.tsx:1033-1055`) — checkpoint 1 must live server-side in `submit()` to cover it. (That path
  also silently discards the template chosen in `WorkflowSelectDialog` — known quirk, don't build on it.)

**Trigger endpoint changes (Python)**: `event` is dead downstream (logged once) → safe to use
`event='review_started'`; `token`/`user_id` are required with no defaults → default them; the unused
`zepth_webhook_secret` (`config.py:43`) is the natural `X-Internal-Secret` for the server ping; the
existing per-key dedup map already covers manual+ping overlap.

*(All v1 findings still stand: dead zone at `submit()`, `date_required` wired to nothing, unauthenticated
rfi-ai routes, silent `_post` failures, no checkpointer/scheduler/M2M identity, signer not enforced
server-side, 500-char + `"approved: "` official-response quirks, `notifications` name taken, branch skew,
migration-numbering collision at 00100, confidence heuristic ceiling 0.85.)*

---

## 3. Decisions taken (defaults — say the word and any of these re-plan)

| Decision | Default | Why |
|---|---|---|
| Drafter trigger seam | **Server-side**, fired at both review-start entry points: end of `advanceManagerResponse` (gated `hasApprovalSteps===true`) + `performAction` `complete_response` branch. Fire-and-forget with `event='review_started'` + `X-Internal-Secret`. | One semantic event, covers every UI path (panel, OfficialResponsePanel, direct API), never fires on the no-reviewer path, eliminates the lost-trigger browser class. Frontend trigger rejected: skipped when assignments empty, dies on navigation. |
| No-reviewer RFIs | No auto-review; the manual "Run AI review" button remains (gate it to the RFI Manager). | Diagram: Drafter belongs to the review stage. |
| Gatekeeper checkpoint seams | #1 in `rfis.submit()` before the status flip; #2 in `createInstance` at ~`:994` (covers `instances/create` AND `instances/start` direct-API path). Server-side authoritative; panel banners are the UI surface. | Client-only gating is bypassable (OfficialResponsePanel, add-approver, direct API, seed scripts). |
| Reset ordering | Move the instance `reset` server-side behind the checkpoint-2 gate (reject BEFORE deleting the old instance). | Fixes the destructive edge found in verification. |
| `selected_rag_agents` | New `rfis` JSONB column written by `buildPayload` at create; returned by `/details`; `load_rfi` fallback. | Only picker field with no server-side home; `review_meta` is clobber-prone. |
| Memory store | Qdrant `closed_rfis` collection, `project_id` keyword-indexed payload + filter | Stack exists; stub expects it; no pgvector in Supabase migrations |
| Event system | Lightweight: internal pings at key transitions + APScheduler safety-net tick; full outbox deferred | Fits the timeline; `review_started` ping (Tool 1) is its first citizen and the pattern generalizes in Tool 5 |
| Code home | Deterministic (intake rules, adopt endpoint, notifications, switch, feasibility sum) in Core Express; LLM/semantic (drafting, dup matching, forecasting, consolidation) in `zepth_agentic` | Checks that block a transaction belong in the service that owns it |
| Per-project switch | `rfi_ai` tab in `ai_project_settings` (review / reminders / digest), UI + enforcement in Tool 4 | Existing authenticated tab pattern; no `projects` migration |
| Service auth | `X-Internal-Secret` both directions (pattern at `internal.routes.ts:12-19`) + zod on rfi-ai routes; AI service-user row for user-FK writes | Pattern exists 30 lines from the open routes |
| In-app feed table | `user_notifications` (the name `notifications` is the email log) | Avoids live collision |
| Required-date clock start | Anchor at `rfi.submitted` for v1; intake-pass anchoring stays the team's open contractual decision | PDF marks it "open decision to settle" |

---

## 4. Step 0 — one-time hygiene (~1–2 h, before Tool 1)

- [ ] **Core repo**: merge `origin/develop` (brings `ca3b33b` ai_ref_doc_ids + signed URLs, SVR migrations
      00102–00109 incl. the 00106 escalation-ladder precedent; expect ~+8 line shifts in
      `workflows.service.ts` past `listTemplates`).
- [ ] **zepth_agentic**: merge `origin/development` commit `8030845` (`ai_ref_doc_ids` on the trigger
      model) or cherry-pick it.
- [ ] **Verify the deployed Supabase DB**: do `rfis.spec_section` / `drawing_refs` columns exist
      out-of-band? (Decides whether `/details` is currently broken — see §2 bug #1.)
- [ ] Confirm where **production** `ZEPTH_BASE_URL` points (PHP `:8765` vs Core `:4000`).
- [ ] Create the AI service user (`ai@zepth`) in Supabase; record its id both sides. Agree
      `AI_INTERNAL_SECRET` env name both sides (Python side: reuse `zepth_webhook_secret`).
- [ ] Migration numbering: two dirs collide at 00100 — new AI tables take the next free **root** number.
- [ ] (Optional) Fix stale CLAUDE.md claims (no APScheduler wiring, no retry in `safe_request`, no
      `backend/submittal_review/`, helpers at `backend/rfi_review/api_helpers.py`).

---

## Tool 1 — The Drafter: complete it and move it to the review stage (~2 days)

**Goal:** the live review becomes trustworthy plumbing in its *new* position: it fires exactly when the
manager submits the RFI into review, its draft can become the official response in one click (human
signs), low-confidence drafts are held back, runs are reliable with visible failures, and the Core
write-back seam is authenticated and whole.

### Work items

**A. Move the trigger to review-start** *(the diagram change)*
1. *(Express)* Fire-and-forget ping in `advanceManagerResponse` after the no-reviewer block
   (`workflows.service.ts:~3244`), gated on `hasApprovalSteps === true`; same ping in `performAction`'s
   `complete_response` branch (`:2078`/`:2123` region). Payload `{rfi_id, project_id,
   event:'review_started'}` + `X-Internal-Secret`, short timeout, try/catch (never blocks the workflow
   write). Reuse the `proxyToDocAI` axios pattern.
2. *(Express)* Fix `/details`: alias `spec_section:specification_section,
   drawing_refs:drawing_reference` in the select (`rfi-ai.routes.ts:115`) — currently the whole call can
   404 and Python gets an empty RFI.
3. *(Python)* Make `load_rfi` Core-native (`graph.py:230-252`): accept the `data:[row]` list shape, then
   `form.setdefault(...)` each of `rfi_type / floors_selected / discipline(_id) / spec_section /
   drawing_refs / selected_rag_agents` from the flat details response — details API authoritative,
   trigger form fields an optional override. Manual trigger keeps working unchanged.
4. *(Python)* Trigger endpoint: default `token`/`user_id`, accept `event='review_started'`, verify
   `X-Internal-Secret` (`zepth_webhook_secret`) on server pings. Keep the dedup map.
5. *(Both)* Persist `selected_rag_agents`: new `rfis` JSONB column (migration), written by `buildPayload`
   (`create/page.tsx:877-900`), returned by `/details`.
6. *(Frontend)* Delete the create-page auto-trigger block (`create/page.tsx:1398-1411` — verified zero
   dependents). Keep the AI picker card. Gate the detail-page manual "Run AI review" button to the RFI
   Manager (today ANY viewer can fire it, `[id]/page.tsx:2437-2458`).
7. *(Frontend)* AI card states for the new timing: "awaiting manager review" (pre-workflow) vs
   "processing" vs "held back" vs done; raise the poll ceiling 2 min → 6 min and re-poll when the
   workflow becomes active (viewers who loaded earlier currently never see the review appear).
8. *(Python)* Reword the floor-for-clash early-stop draft text for its new audience (the manager, not the
   contractor — `graph.py:435-438`); it stays as a backstop only (Gatekeeper owns intake). Note it only
   works if `rfi_type` loads via the new details fallback.

**B. Adopt as official response** *(unchanged from v1)*
9. *(Express)* **Enforce the signer first**: caller == `rfis.rfi_manager_id` in `advanceManagerResponse`
   AND the direct `/rfis/:id/official-response` path (`rfis.service.ts:838-846`); stop trusting body
   `user_id` (`workflows.controller.ts:222`).
10. *(Python)* Emit a discrete `suggested_response` field (split the "## Draft response and
    recommendation" section, `prompts.py:104-109`) into `review_meta` + payload.
11. *(Express)* `POST /api/rfis/:id/ai-draft-adoption` (authenticated, zod — mirror
    `submittal-ai.routes.ts:58-75`): records `adopted | edited | discarded` + final text + diff in
    `rfi_ai_reviews`. Advisory only.
12. *(Frontend)* Adopt button in `AiRfiReviewSection` footer (copy `AiSubmittalReviewSection.tsx:433-575`
    machinery), gated Manager + Lead, hidden when held back. Pre-fill `OfficialResponsePanel`: add
    `initialValue` prop, **raise the 500-char `maxLength`**, **strip the `"approved: "` prefix**
    pollution; provenance line "drafted by AI, edited and signed by <name>"; record adoption on sign.
    No auto-anything (PDF rule).
13. Surface to the team: the `advanceManagerResponse` always-writes-`answered` quirk (§2 bug #5) — the
    adopt flow works around it, but it deserves its own fix decision.

**C. Confidence floor** *(unchanged)*
14. *(Python)* Recalibrate the heuristic (ceiling 0.85 vs High≥0.80, `graph.py:808-816`); gate: below
    floor (start 0.55, config) → save with `held_back:true`, no `suggested_response`.
15. *(Frontend)* Held-back card ("The AI couldn't reach a confident answer" — citations visible, no adopt
    button); kill the `'High confidence'` string default (`[id]/page.tsx:844`).

**D. Reliable runs + seam hardening** *(unchanged)*
16. *(Python)* Fix `_post` silent failures (raise/typed error, `api_helpers.py:22-32`); bounded retry
    (3×) on write-backs; final failure → `ai_review_status='failed'` + `error_message`. Dedicated
    `rfi_ai_callback_base_url` config (stop riding `zepth_base_url`).
17. *(Express)* Auth the seam: `X-Internal-Secret` middleware on `/api/request-for-information/*` +
    `/api/ai/trigger-rfi-review`; zod on every rfi-ai payload. Implement the two stubs:
    `loadRfiResponses` (real step responses + `rfi_review_responses` — also unblocks revision
    gap-analysis, which now matters MORE since the manager's initial response exists by trigger time) and
    `addResponse` (decide: implement as a real "AI review" response row, or drop the node-9 call;
    planner assumes implement — note the "AI Pre-Review" label should become "AI Review").

**Traps:** review starts only when reviewer steps exist — direct-answer RFIs get no draft (by design;
manual button covers it); double-fire protection = Python dedup map + skip-if-completed-review check in
the handler; keep single-worker uvicorn until Tool 5; the `"approved: "`/500-char fixes must land in the
same change as adopt or drafts get corrupted.

### Manual test checklist
- [ ] Contractor submits an RFI → **no** review fires; AI card shows "awaiting manager review".
- [ ] Manager adds reviewers + Save → review fires within seconds (server log shows `review_started` ping); card flips to processing → done with numeric confidence; reviewers see the cited analysis.
- [ ] Manager answers directly with **no reviewers** → no auto-review; manual button (manager-only) still works.
- [ ] `/details` returns title/description/rfi_type/floors/spec/drawing + selected_rag_agents (bug #1/#5 fixed); a review run with NO form payload (server ping) produces the same-quality plan as a create-page run used to.
- [ ] Curl rfi-ai routes + trigger without the secret → 401; with it → OK.
- [ ] Kill Core mid-run → run ends `failed` with `error_message` (no fake SUCCESS log).
- [ ] Low-confidence RFI → held-back card, no adopt button.
- [ ] Adopt → response box pre-filled in full (no truncation, no `approved:` prefix) → manager signs → `answered`, provenance + `adopted` recorded; edit-then-sign → `edited` + diff; dismiss → `discarded`.
- [ ] Non-manager posts manager-response with spoofed `user_id` → rejected. Non-manager viewer sees no manual-trigger button.
- [ ] Revision RFI → gap analysis lists prior responses (real `loadRfiResponses`).

---

## Tool 2 — The Memory: closed-RFI corpus + adoption capture (~0.5–1 day)

*Unchanged from v1 — the diagram update doesn't touch it.*

**Work items:** `backend/rfi_memory/` package; Qdrant `closed_rfis` collection (1536-dim cosine,
`project_id` keyword payload index, filter on every query — never cross-project); payload
`{project_id, rfi_id, rfi_number, title, question, official_response, rfi_type, discipline, closed_at,
commercial_override}`; `POST /api/rfi-memory/ingest` + `/search` (internal-secret, idempotent upserts);
Core `close()`/`redistribute()` fire-and-forget ingest pings; backfill script
`scripts/ingest_closed_rfis.py --project-id N`; light up the graph — `duplicate_check` queries the
collection (strong ≥ ~0.85 → `duplicate_match`; borderline → "related RFIs"), precedent injection = top-3
labeled block in `_assemble_context` (`graph.py:677-757`), `commercial_override` entries excluded; delta
capture on Tool 1 adoption events (adopted-verbatim / lightly-edited / rewritten / discarded via
similarity) into `review_meta.adoption`. Retire the dead `ai_closed_rfi_index_path` setting. Normalize
`rfi_ai_reviews.rfi_id` (TEXT, no FK) while touching the table.

**Note (from the new run):** `review_meta` is clobbered wholesale by `saveAiReview` — adoption/delta
records must merge-update or live in dedicated columns, not blind upserts.

**Traps:** Qdrant optional at startup → all Memory consumers degrade gracefully; never block closing on
ingest.

### Manual test checklist
- [ ] Close an RFI → point in Qdrant, right project only; other project's search → zero hits.
- [ ] Backfill → count matches closed RFIs; re-run → idempotent.
- [ ] Review on a similar question → precedent cited in the draft, `duplicate_match` populated.
- [ ] Adopt (verbatim vs edited) → correct delta category recorded, survives review re-runs (no clobber).
- [ ] Qdrant down → review still completes, warning logged.

---

## Tool 3 — The Gatekeeper: TWO checkpoints (~1 day)

**Goal:** completeness + duplicate checks at **contractor submission** (checkpoint 1) and **again at the
RFI Manager step** before the RFI moves into review (checkpoint 2). Verdicts: pass (invisible) / return
(fix-list in minutes) / escalate (v1: pass-through). Every return logged with reasons.

### Work items

**Checkpoint 1 — contractor submission (server-authoritative)**
1. *(Express)* Deterministic rules inside `submit()` before the status flip (`rfis.service.ts:433`):
   per-`rfi_type` required fields (clash/discrepancy → floors; spec query → spec section; drawing refs
   when the question cites drawings), attachment sanity, `date_required` present/not-past. One printable
   config map, with a per-project `shadow` flag (log verdicts without enforcing). Structured
   `{verdict:'return', fixes:[{field, reason}]}`; RFI stays pre-submit. Log every return
   (`rfi_intake_log` or AI-tagged action row). **Server-side placement covers BOTH submit paths** —
   create page and the detail-page draft submit (`[id]/page.tsx:1033-1055`), which has no create-page
   context.
2. *(Express)* Duplicate check in the same path: Memory search (Tool 2), timeout ~1.5 s, fail-open;
   strong match → `{duplicate:{rfi_number, title, answer_excerpt, score}}` in the response. Never blocks
   — "Submit anyway" always available; if they proceed, the reference travels with the submission.
3. *(Frontend)* Create page: on `return`, **stay on the page** (drop the 800 ms auto-navigate), red
   fix-list banner mapped onto `fieldErrors` (+ `.border-red-500` scroll convention); amber duplicate
   banner "⚠ Similar to RFI-0042 — view answer / Submit anyway". Same banners on the detail-page submit
   dialog. Resubmission (`revision_required→draft→submit`) passes the same door.

**Checkpoint 2 — the manager step (new in v2)**
4. *(Frontend, pre-work)* Fix the `setSnack` `ReferenceError` in `ConfigApproversPanel` (pass a snack
   callback prop) — the banner logic lands in that component.
5. *(Express)* The same rules + duplicate check inside `createInstance` at the `module==='rfis'` gap
   (~`:994`): re-validate the RFI (fields may have degraded/changed since submission; duplicates may
   have closed since), BEFORE the instance insert. Error return blocks the flow (the panel already
   hard-stops on `status:'error'`, `page.tsx:465`). **Move the instance `reset` server-side behind this
   gate** so a rejected reconfiguration never deletes the existing workflow. This seam also covers the
   direct-API `instances/start` path.
6. *(Frontend)* Checkpoint-2 surfaces in `ConfigApproversPanel`: fix-list banner between the Review Flow
   list (`:673`) and the footer (`:674-679`); duplicate hit → "close as duplicate" proposal for the
   manager (one click opens the close flow referencing the old RFI — human confirms, nothing
   auto-closes) + compact mirror in the Manager strip (`:1676-1711`) so the manager sees it before
   opening the panel.
7. *(Python — optional polish)* One LLM pass composing the polite return notice from the deterministic
   fix list; v1 templates fine.
8. Move the floor-for-clash rule to intake rule #1 (both checkpoints); the in-review copy stays as a
   never-fires backstop.

**Traps:** false-return rate is the trust metric — strict-fields-only first, shadow mode per project;
checkpoint-2's duplicate call is synchronous inside a non-transactional write sequence — try/catch,
timeout, warn-don't-block on infrastructure failure (block only on deterministic rule failures).

### Manual test checklist
- [ ] Clash RFI without floors → returned in seconds with "Floor not specified"; not submitted; log row with reasons. Same from the detail-page draft-submit path.
- [ ] Fix + resubmit → passes clean.
- [ ] Near-duplicate question at submit → banner with signed answer; "Submit anyway" proceeds and the precedent is visible to the manager.
- [ ] Reworded duplicate → still caught; unrelated question → no banner.
- [ ] Manager opens Add Reviewers on an RFI whose duplicate closed YESTERDAY → checkpoint-2 banner + close-as-duplicate proposal; confirming closes with reference (human click).
- [ ] Checkpoint-2 rejection on a reconfiguration → existing workflow instance NOT deleted.
- [ ] Shadow mode on → verdicts logged, nothing blocked. Qdrant down → submission unaffected.

---

## Tool 4 — The Messenger + bell + per-project switch (~1 day)

*Unchanged from v1 — the diagram update doesn't touch it.*

**Work items:** `user_notifications` table (+ `notification_suppressions` log; unique `dedupe_key`);
`messenger.service.ts` single entry point enforcing idempotency, cooldowns (HSE stamp pattern,
`internal.routes.ts:112-220`), quiet hours (v1 constant 20:00–07:00), per-project switch, per-person
roundups (group by recipient); email channel via `sendNotification` + revive/add RFI reminder +
escalation templates; authenticated list/unread/mark-read routes + internal notify route; bell + drawer
in `Header` (wire the dead `onNotificationsClick`); daily digest job (in-process interval + catch-up
guard) → one risk-ranked list per manager (v1 ranking: overdue → due-in-2-days → in-your-court-idle;
forecast ranking upgrades when Tool 5 lands) and replace `ai/dashboard` STATIC_NUDGES with the real feed;
**per-project switch**: `ai_project_settings` tab `rfi_ai` `{review, reminders, digest}` (default off) +
settings UI + enforcement (create-page AI card + `review_started` ping honor `review`; messenger honors
`reminders`/`digest`; toggle changes audited). Retro-gate Tools 1–3 surfaces on `review`.

**Traps:** don't name anything `notifications`; facts-to-holders/names-to-leaders tone lives in template
config; the in-process interval dies with the process — Tool 5's tick becomes the backstop.

### Manual test checklist
- [ ] Internal notify → bell badge + drawer + email + log row. Same dedupe_key again → suppressed + logged.
- [ ] Quiet-hours send → deferred to morning. Reviewer with items on 3 RFIs → one roundup.
- [ ] `reminders` off → suppressions only; toggle change audited. `review` off → no AI card, no auto-review on manager save.
- [ ] Digest fires → one ranked list per manager, in-app + email.

---

## Tool 5 — The Manager: one AI process owner per RFI (~1.5–2 days)

**Goal:** born at submission (clock from `date_required`), day-0 feasibility warning **at the manager
step as the workflow is built**, re-forecast on every change, chases the manager through the dead zone,
runs the ladder through the Messenger, writes the closure record. Never moves deadlines, propose-only.

### Work items
1. *(Express, migration)* `rfi_process_state`: `{rfi_id UNIQUE FK, project_id, status, plan jsonb,
   forecast_date, health, ladder jsonb, interventions jsonb[], closure_record jsonb, timestamps}` —
   durability in Postgres, restarts lose nothing.
2. *(Express)* Extend the Tool-1 ping into the lightweight event set (all fire-and-forget, internal
   secret, logged, never block): `rfi.submitted` (`submit()`), `workflow.instance.created`
   (`createInstance`), `review.started` (already exists — both entry points), `step.activated`
   (`activateStep` — **also covers the dynamic-step and add-approver activations** found in
   verification: `:3193-3200`, `:1999`, `:3357/:3380`), `manager.responded`, `official_response.issued`,
   `rfi.closed`, `rfi.redistributed` → `POST /api/rfi-manager/event`.
3. *(Express)* **Day-0 feasibility at the checkpoint-2 seam** (`createInstance` ~`:994`, shares Tool 3's
   gate): Σ `config.deadline_days` over non-skeleton approval steps (sequential templates already
   normalized at `:148`; absent config defaults to 5 — flag the default in the warning) vs days to
   `date_required` → doesn't fit → warn (via Messenger) **while the manager is building**, and mirror the
   warning in `ConfigApproversPanel` beside the amber hint (`:671`; needs a `dateRequired` prop —
   verified inputs all present).
4. *(Python)* `backend/rfi_manager/` idempotent event handlers: submitted → create state, start
   dead-zone manager-chase ladder (no instance after T1/T2/T3 → nudge/firm/lead); workflow events →
   recompute plan against the LIVE step structure (reviewer added mid-flow = just another event),
   re-forecast (current deadlines + remaining allocated days), act on the forecast (blocking branch
   only); step ladder T−2 → deadline-day → +1 lead → +3 exec digest, one rung at a time, all through
   Messenger with dedupe keys, every intervention appended; `official_response.issued` +
   `revision_required` → revision timer; closed → closure record (planned vs actual, ball-holder
   durations, every send), terminate; redistributed → post-closure tail.
5. *(Python)* Safety-net: wire APScheduler into `main.py` lifespan — 15-min scan of active state rows
   via Core (catches lost pings; advances time-based rungs), daily 07:30 tick feeds digest forecasts.
   Internal-secret + AI service user for any `performed_by` writes.
6. *(Express + Frontend)* State read endpoints → health chip on the RFI list + forecast banner in the
   Manager strip ("At this pace, closure lands 2 days late — Reviewer B is blocking").
7. Hard limits in code review: no deadline writes, no reassignments (propose-only), all sends via
   Messenger; cost/time-impact RFIs → stricter ladder + always in digest.

**Traps:** treat SLA `auto_approve` completions as state changes; `advanceManagerResponse` stamps
`answered` even at assign-time (§2 #5) — the Manager must key on workflow/step state, **not** on
`rfis.status`; backfill state rows for already-open RFIs; same-event-twice is normal (tick + ping);
`reminders` off → forecast silently, send nothing.

### Manual test checklist (shrink thresholds in dev config)
- [ ] Submit with a tight `date_required`; manager picks a template whose steps can't fit → warning appears in the panel while building + Messenger warning on save.
- [ ] Leave submitted RFI unconfigured past T1/T2 → chase nudges in order, one rung at a time, logged.
- [ ] Configure workflow → plan recomputes; health chip + forecast appear.
- [ ] Stall a reviewer → T−2 / deadline-day / +1 ladder, each exactly once (re-run tick → no dupes).
- [ ] Add a reviewer mid-flow (Add Reviewer dialog) → picked up (step.activated), forecast updates, pressure only on the blocking branch.
- [ ] Restart both servers mid-lifecycle → nothing lost; tick resumes.
- [ ] Sign + close → closure record complete; manager terminated. Redistribute → tail appended.
- [ ] `reminders` off → forecasts continue, zero sends (suppressions logged).

---

## Tool 6 — The Assembler: consolidated official response (~0.5–1 day)

*Substantively unchanged from v1; two refinements from the new run.*

**Work items:** stage-completion trigger (last reviewer step of a stage completes in `advanceWorkflow`'s
end-branch region → `review.stage_completed` ping) + on-demand manager trigger ("Compose proposed
response"); `backend/rfi_assembler/` LLM merge (direct-ChatOpenAI + 3-retry pattern): inputs = real
`loadRfiResponses` (Tool 1) + AI draft + citations + precedents; outputs `{proposed_response,
per_reviewer_summary[], conflicts[], confidence}`; contradictory positions → withhold proposal, ESCALATE
to the manager quoting both (Messenger); store in `rfi_ai_reviews` (merge-update, not clobber);
proposed-response card above `OfficialResponsePanel` with attribution chips + conflict badges (also
per-response in the timeline) + the Tool-1 adopt machinery; signed-vs-proposed delta → Memory.

**Refinements:** (a) the manager's *initial* `advanceManagerResponse` text ("Assigned to reviewers" or a
real preliminary answer) is now visible via `loadRfiResponses` — include it as context, don't treat it
as the signed answer; (b) `join_mode='any'` stages → consolidate what exists, note absentees; (c)
single-reviewer/no-reviewer RFIs → Assembler stays out (Tool 1's adopt covers them).

### Manual test checklist
- [ ] 2 parallel reviewers agree → merged, attributed proposal → adopt → sign.
- [ ] Contradictory answers → no auto-proposal; conflict escalation quotes both; badges shown.
- [ ] Compose mid-stage (`join_mode any`) → partial merge, absentees noted.
- [ ] Adopt-with-edits → delta to Memory. Single-reviewer RFI → no Assembler card.

---

## 5. Sequence & estimates

| Order | Tool | Estimate | Cumulative |
|---|---|---|---|
| 0 | Hygiene (branch syncs, DB check, secrets, service user) | 1–2 h | — |
| 1 | Drafter (trigger move + adopt + floor + reliability + seam) | ~2 d | 2 d |
| 2 | Memory | ~0.5–1 d | 3 d |
| 3 | Gatekeeper (two checkpoints) | ~1 d | 4 d |
| 4 | Messenger (+ bell + switch + digest) | ~1 d | 5 d |
| 5 | Manager | ~1.5–2 d | 7 d |
| 6 | Assembler | ~0.5–1 d | 8 d |

Above the sheet's 5 days because verification keeps surfacing real hidden scope; v2 adds the trigger
move, the second Gatekeeper checkpoint, and three bug fixes in the touched seams (`/details` columns,
`load_rfi` Core shape, `ConfigApproversPanel` crash).

**Deferred:** weekly trust report (Memory records everything from day one); full transactional outbox
(pings/tick drop-in replaceable); reassignment proposals; multi-worker uvicorn; reference-docs relational
table; the `advanceManagerResponse` always-`answered` quirk (surfaced, needs a team decision).

**Success metrics from day one:** % closed by `date_required`; median submit→official-response (dead-zone
metric); intake false-return rate (~0 target); duplicate catch rate; AI-draft adoption rate; escalations
resolved before breach.

---

## 6. Open questions for the team (none block Tool 1 except #1)

1. **Deployed DB check** — do `rfis.spec_section`/`drawing_refs` exist out-of-band? (Decides if today's
   reviews are already running with empty title/description; the alias fix ships either way.)
2. **Production `ZEPTH_BASE_URL`** — PHP `:8765` or Core `:4000`?
3. **Required-date clock start** — submission or intake pass (contractual; v1 anchors at submission).
4. **`addResponse`** — implement as a real AI response row (planner assumes yes) or drop from node 9?
5. **Gatekeeper go-live** — shadow mode on one project first? (Config flag either way.)
6. **The `answered`-at-assign quirk** — fix `advanceManagerResponse` to stop stamping
   `official_response`/`status='answered'` when merely assigning reviewers? (Planner works around it;
   fixing it is cleaner but touches existing behavior.)
