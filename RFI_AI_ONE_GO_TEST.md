# RFI Process Owner — One-Go Manual Test (all 6 tools in a single RFI journey)

One RFI, submitted → reviewed → consolidated → closed, touching every AI tool in order.
Do it with two browser sessions: **Contractor/Creator** (any project member) and **Omar
Siddiqui** (RFI Manager of project 108, Marina Bay Tower). A third login for one extra
reviewer makes step 7 richer but isn't required.

> Dev thresholds: `.env` has `RFI_DEADZONE_RUNGS_DAYS=0,1,2`, so dead-zone chases fire the
> same day. The APScheduler tick runs every 15 min — where a step says "wait for the tick"
> you can instead wait ≤15 min or restart uvicorn (it ticks on startup).

---

## Stage 1 — The Gatekeeper (Tool 3) at submission

1. As the Contractor, go to **RFI → Create**. Choose type **Clash / Discrepancy**, fill
   Title + Question ("Rebar congestion at core wall C-12 conflicts with the cast-in conduit
   run on Level 12 — confirm which governs"), attach one drawing PDF. Fill ALL the fields
   the form itself marks required (Priority, Schedule Impact, company, manager, due date) —
   but **leave Floor/Level empty**. (Floor is deliberately not form-checked: it's the AI's
   rule, not the form's.)

   > Two validation layers exist. If you skip a form-required field like Priority, the
   > form's own instant toast blocks you — no server call, no AI; that's layer 1 and it's
   > correct. The Gatekeeper is layer 2, server-side, and owns the type-specific rules
   > (clash→floors, spec query→spec section) + the duplicate check.
2. Click **Submit**.
   - ✅ The form lets it through — then the **Gatekeeper** returns it: you stay on the
     page and a red fix-list banner appears — "Clash/discrepancy RFIs must state the
     floor(s)" — with the field glowing red. The RFI is **not** submitted (checkpoint 1).
3. Fill in the floor(s). Give **Date Required ≈ 10 days from today**. Re-submit.
   - ✅ Passes clean. (If the question closely matches an already-closed RFI you'd get an
     amber "Similar to RFI-xxxx — view answer / Submit anyway" banner — that's the
     duplicate check backed by the Memory. Try it later by re-wording a closed RFI's title.)

## Stage 2 — The Manager (Tool 5) is born + dead-zone chase

4. Do nothing for a few minutes. As Omar, look at the **bell** (RFI module).
   - ✅ A state row now exists for the RFI (list page shows nothing yet — it's healthy).
   - ✅ With dev rungs `0,1,2`, after the next 15-min tick the **dead-zone chase** arrives:
     "AI CHASE — configure the review" (the RFI sits submitted with no workflow).
     One rung only — re-running the tick must NOT duplicate it (dedupe key).

## Stage 3 — Feasibility + the Drafter (Tool 1) at review start

5. As Omar, open the RFI → **Add Reviewers**. Pick the 3-way template, and set the step
   deadline-days so their **sum exceeds the days left** to Date Required. Save.
   - ✅ Bell: orange **DOESN'T FIT** feasibility warning (needs N days, only M available) —
     Tool 5's day-0 check at the checkpoint-2 seam.
   - ✅ Within seconds the **Drafter** fires (review_started): the purple **AI RFI Review**
     section flips to processing, then a full cited report (RFI info, executive summary,
     drawings reviewed, spec excerpts, draft response, confidence %). Reviewers see it too.
   - ✅ Omar's bell gets **AI REVIEW ready**.
   - ✅ The **Responses** panel does NOT show a "Zepth AI" row — the AI's report lives only
     in its own section.
6. On the **RFI list**, find the row.
   - ✅ If the forecast now overshoots Date Required, an **"AI · AT RISK" / "AI · LATE"**
     pill sits under the reference id, with the rich explainer tooltip (forecast vs
     required date, where it's stuck).

## Stage 4 — Reviewers respond with AI help (Tools 1 + 4)

7. As each reviewer (Yasmin/rahul/Layla logins), open the RFI → **Add Response**.
   - ✅ Inside the dialog, above the comment box: purple **AI suggestions** strip with
     "The Drafter — AI draft from project documents" → **Preview** expands, **Insert**
     drops the full text (up to 5000 chars) into the box. Edit a line, submit.
   - ✅ Their responses appear in the **Responses** card, long ones clamped to 2 lines
     with **View all / Show less**.
8. Stall one reviewer past their step deadline (or shrink `RFI_STEP_RUNGS_DAYS`).
   - ✅ Bell: cyan **DEADLINE** reminder at T-2/T0, red **ESCALATION** at +1 — one rung per
     tick, never duplicated. (Tool 5 ladder through the Messenger.)

## Stage 5 — The Assembler (Tool 6) consolidates

9. Let the LAST reviewer submit their response (workflow completes).
   - ✅ Omar's bell: emerald **PROPOSAL** — "consolidated response proposed — review & sign".
   - ✅ The RFI detail page stays clean (no extra panels) — the proposal lives at Close.
10. As Omar, click **Close RFI**.
    - ✅ The **AI Proposed Response** leads the response list: Sparkles avatar, "AI
      PROPOSAL" chip, all reviewers merged with attribution, 2-line clamp + View all.
      No "Subject:", no "Dear …", no [brackets] — publishable as-is.
    - ✅ **Use as closing comment** fills the Closing Comment box and auto-scrolls you to
      it (fully editable there). Closing Comment has **no red asterisk** (optional).
    - Conflict drill (optional): before the last reviewer responds, have two reviewers
      give contradictory answers ("overlap must be 150mm" vs "100mm max — reject 150").
      ✅ Red **CONFLICT** escalation in the bell quoting both positions; on the Close page
      a red strip says the proposal was withheld; no proposal text is offered.

## Stage 6 — Close: Memory ingest (Tool 2) + closure record (Tool 5)

11. Select the AI proposal (and/or reviewer responses), pick a distribution list, close.
    - ✅ RFI goes **closed**; the official response records "Zepth AI — the Assembler" as
      one of the sources if you selected it.
12. Prove the **Memory** learned it: create a NEW draft RFI whose question paraphrases the
    one you just closed, and submit it.
    - ✅ Amber duplicate banner citing the just-closed RFI with its signed answer
      (Gatekeeper checkpoint reusing Tool 2's corpus). Delete the probe RFI afterwards.
13. (Terminal, optional) Closure record:
    `curl -s -X POST localhost:4000/api/request-for-information/processState/get \
      -H "X-Internal-Secret: $INTERNAL_SECRET" -H "Content-Type: application/json" \
      -d '{"rfi_id": <ID>}'` → ✅ `closure_record` filled: planned vs actual days,
    `met_required_date`, every AI intervention listed; state `status: closed`.

## Stage 7 — The daily digest (Tool 4)

14. Next morning (or force it: restart Express and wait for the digest window / trigger),
    Omar's bell shows one **AI DIGEST** entry.
    - ✅ Opens the in-place dialog (never navigates away): grouped Overdue / Due soon /
      In your court / Ready to close, each row deep-linking to its RFI.

---

### Pass criteria in one line
Bad submission bounced with reasons → chase until configured → doesn't-fit warning →
cited AI draft at review start → suggestions inside every response box → one attributed
AI proposal at Close (or a conflict escalation) → closed RFI enters the Memory and powers
the next duplicate catch → closure record + morning digest.

### Known intentional behaviors (don't file as bugs)
- RFIs answered directly **without reviewers** never get an Assembler proposal (nothing to
  merge — the Drafter's suggestion covers them).
- The AI never sends to the contractor, never moves deadlines, never signs — every send is
  a bell/email to your own team; signing is always the human click.
- Re-running a review replaces the AI's analysis but never clobbers the Assembler column.
