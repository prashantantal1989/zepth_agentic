# Zepth Core — Security Remediation Implementation Plan

> **Planning document only. No code has been changed.**
> Prepared 2026-08-12. Basis: the "Zepth Core — Code Review" (30 Jul 2026) PDF, cross-checked against the *current* state of both repositories on disk. Several findings were already remediated in commit `d155a29` after the review was written, so this plan tracks the **actual open state**, not the PDF's stale snapshot.

---

## 0. Scope & the two-repo picture

The PDF audits **Zepth Core**, which is one repo made of two deployables plus a separate AI service:

| Repo / part | On disk | Stack | Role |
|---|---|---|---|
| **zepth-core-platform** — Express server | `/Users/untitled folder/zepth-core-platform/server/` | Express + Supabase (`supabaseAdmin`, service role) on `:4000` | The API "single front door" — **where almost all backend security fixes land** |
| **zepth-core-platform** — Next.js frontend | `/Users/untitled folder/zepth-core-platform/src/` | Next.js 15 (App Router) | The UI — **where all frontend fixes land** |
| **zepth_agentic** — Document_AI | `/Users/untitled folder/zepth_agentic/backend/` (this working dir) | FastAPI + LangGraph on `:8000` | The AI backend. Not audited by the PDF, but it is the *other side* of an unauthenticated integration seam — see §4 |

**Key integration fact:** the frontend never calls the AI service directly. Every AI call goes `frontend → Express (:4000) /ai/* proxy → Document_AI (:8000)`. The user's JWT is forwarded **in the request body as `token`**, not as an `Authorization` header (`server/src/services/ai-chat.service.ts:58`; Document_AI reads it via `UserTokenAuth`, `backend/auth/user_token.py`). This seam is where the two repos meet and is the source of a new class of finding the original review did not cover (§4).

---

## 1. Current state — what is already fixed vs still open

Verified on disk 2026-08-12 (Express HEAD `155b111`). **Do not re-fix the green rows.**

### PDF Critical (5)
| # | Finding | PDF said | **Current verified state** | Work left |
|---|---|---|---|---|
| C1 | Unauth arbitrary file-write RCE (`save-test-data`) | Delete it | 🟡 **Partially fixed** — `save-test-data` deleted, but **two more unauth debug write routes remain**: `src/app/api/save-form/route.ts:13`, `src/app/api/save-transition/route.ts:56` | Delete both remaining routes |
| C2 | Hardcoded service-role key in seed scripts | Rotate + env + scrub history | 🟡 **Partially fixed** — two original scripts now use `process.env`, but a **NEW hardcoded service-role JWT** appeared: `server/src/scripts/seed-incidents-project108-full.js:10`; plus a JWT literal in `REMEDIATION-PLAN.md:70` | Rotate key **now**, env-ify the new script, scrub history, add a pre-commit secret scan |
| C3 | Committed Playwright session tokens (`e2e/.auth/user.json`) | gitignore + regenerate | 🟢 **Fixed** — untracked, `.gitignore:85-86`, `e2e/auth.setup.ts` present | None (optionally scrub old history) |
| C4 | Cross-tenant IDOR on read endpoints | Ownership check per module | 🟡 **Partially fixed** — RFI closed via `userHasProjectAccess()` (`rfis.service.ts:117`); **meetings, materials, activities, and every other by-id read remain wide open**; `requirePermission` still fails open (`permissions.middleware.ts:326`) | Roll the helper out to **all** by-id reads; make middleware fail closed |
| C5 | Stored XSS via `dangerouslySetInnerHTML` | Shared `<SafeHtml>` | 🟢 **Fixed** — `src/components/common/SafeHtml.tsx` exists (isomorphic-dompurify, allowlisted), adopted at 18 sites; mail body sanitized | Harden residual `.innerHTML =` in rich-text editors (§5, low) |

### PDF Should-Fix (8)
| # | Finding | Current state | Work left |
|---|---|---|---|
| S1 | 180-day JWT in localStorage | 🔴 Still present (`.env.example:8`, `env.ts:14`; localStorage + non-httpOnly cookie) | Shorten TTL + refresh token; httpOnly cookie |
| S2 | `requireAuth` accepts query/body token | 🔴 Still present (`auth.middleware.ts:16-19`) | Header-only after FE migration |
| S3 | Build-safety disabled | 🔴 Still present (`next.config.js:16,19`) | Un-ignore, scope-exclude seed scripts |
| S4 | `console.*` in prod incl. apple-callback token logging | 🔴 Still present (178 `console.log`, 502 total; `apple-callback/route.ts:22`) | `removeConsole`, strip auth logs |
| S5 | `useApi` swallows errors / duplicate hook | 🔴 Still present (`useApi.ts:83` commented throw; `usePaginatedList.ts:64`; `useApi-new.ts`) | Restore throw, consolidate |
| S6 | No rate-limiting / helmet | 🔴 Still absent (`server/package.json`, `app.ts:84` cors-only) | Add `helmet()` + `express-rate-limit` on auth |
| S7 | RLS `USING(true)` on tenant tables | 🔴 Still present (`00001_initial_schema.sql:40` + others) | Audit + scope; note service-role bypasses RLS anyway |
| S8 | God components, no tests | 🔴 Still present (`rfis/[id]/page.tsx` = 2,867 lines) | Extract + test detail pages |

### PDF Nice-to-Have (5)
| # | Finding | Current state |
|---|---|---|
| N1 | Middleware presence-only auth | 🔴 Still present (`src/middleware.ts:39`) |
| N2 | Four UI systems + moment&date-fns | 🔴 Still present (MUI + Radix + Syncfusion + recharts; both date libs) |
| N3 | Dead/stub code (signup resend no-op; stray `os` import) | 🟡 Mixed — signup no-op still present (`signup_success/page.tsx:14`), stray `import {platform} from 'os'` still present (`authSlice.ts:9`); `report/page.tsx` error handling **fixed** |
| N4 | Vulnerable `xlsx@0.18.5` | 🔴 Still present (`package.json:106`) |
| N5 | Unbalanced event listeners | 🔴 Likely still present (low) |

### New findings (not in the PDF — surfaced by this analysis)
| # | Finding | Where | Severity |
|---|---|---|---|
| **X1** | **Unauthenticated service-role AI callback routes** — anyone who can reach `:4000` can write `rfi_ai_reviews` / `submittal_ai_reviews` via `supabaseAdmin` | `server/src/routes/rfi-ai.routes.ts` (mounted `app.ts:177`, **no `requireAuth`**), `submittal-ai.routes.ts` (`app.ts:179`), `POST /api/ai/chat` (`ai-chat.routes.ts:9`) | **Critical** |
| **X2** | Tenant-isolation tests are fail-quiet — they *accept* the IDOR | `multi-tenancy.test.ts:144-160` (real assert commented, asserts `[200,500]`); `rls-tenant-isolation.test.ts` reads via admin client | High (masks C4) |
| **X3** | New hardcoded service-role JWT (rolled into C2) | `seed-incidents-project108-full.js:10`, `REMEDIATION-PLAN.md:70` | Critical |
| **X4** | Document_AI itself has fully unauthenticated endpoints | `backend/api/routes.py` — `/api/drawing/*`, all `/api/submittal-review/annotation*` (§4) | High |

---

## 2. What the AI layer (`zepth_agentic` / Document_AI) provides today

So the plan is grounded in what actually exists. This service is **not** what the PDF audited, but its endpoints are exposed to the same network and reachable through the Express proxy.

**Agents (40+ registered, `backend/agent/registry.py`):**
- 7 **legacy** domain agents (no prefix → PHP API `:8765`): `doc_register`, `submittal`, `authority_approval`, `rfi`, `risk_module`, `mail`, `transmittal`.
- 26 **`core_` agents** (→ Express `:4000/api`): `core_rfi`, `core_submittal`, `core_meeting_minutes`, `core_ncr`, `core_daily_reports`, `core_risk`, … — read-only list/detail tools.
- 9 **compliance RAG agents** (Qdrant only, no API/auth): `fidic_contract`, `dubai_building_code`, `green_building`, `osh_code`, `mechanical_spec`, `architectural_spec`, `electrical_spec`, `ts_landscape`, `ts_structure`.
- 2 **review agents**: `submittal_review`, `rfi_review` (RAG + vision).
- `vec_*` / `edge_*` are placeholders only — not built.

**Endpoints (`backend/api/routes.py`, prefix `/api`):**
- Auth-carrying (JWT in body → `UserTokenAuth`): `/agent/chat`, `/supervisor/chat`, `/kpis/{id}`, `/daily-report/{id}`, `/submittal-review/trigger`, `/rfi-review/trigger`, `/submittal-review/gemini-trigger`.
- **No auth at all**: all `/drawing/*` (upload, status, pdf, export-excel, bbs-data, details) and all `/submittal-review/annotation*` + `/annotate-upload` (**X4**).

**Graphs:** supervisor (10-node orchestrator), RFI review (9-node pipeline), analysis (report/chart builder); submittal review is a ReAct agent + `submittal_review_service.py` orchestrator (no dedicated graph file despite CLAUDE.md).

**Recent additions:** Gemini annotation pipeline (`gemini_vision_analyzer.py` + `anchor_resolver.py` + `gemini_annotation_store.py`), beam/BBS extraction (`beam_extractor.py`, `beam_detail_extractor.py`), exposed via the `/drawing/*` and `/submittal-review/*` endpoints above.

**Secrets:** none hardcoded in this repo (verified). `.env` is gitignored.

**AI-review callback direction:** currently the submittal/RFI review services write results back to the **legacy PHP API**, not to Zepth Core. The Zepth Core callback routes (`rfi-ai.routes.ts`, `submittal-ai.routes.ts`) exist on the Express side to *receive* AI results but are the unauthenticated surface X1.

---

## 3. Remediation plan — phased

Effort key: **S**=<½ day, **M**=½–2 days, **L**=>2 days. "Repo" is CORE-server, CORE-fe, or AI.

### Phase 0 — Secrets & exposed write endpoints (do first, hours not days)

**P0.1 — Rotate & purge the service-role key (C2/X3)** · CORE-server · M
- Rotate `service_role` in the Supabase dashboard **now** — treat the committed one as compromised (it does not expire until 2091).
- Replace the literal in `server/src/scripts/seed-incidents-project108-full.js:10` with `process.env.SUPABASE_SERVICE_ROLE_KEY` (match `seed-risk-demo.ts:13-16`, which throws if unset). Remove the JWT literal from `REMEDIATION-PLAN.md:70`.
- Scrub both from git history (`git filter-repo` / BFG) — deleting the line is not enough.
- Add a pre-commit secret scanner (`gitleaks` / `trufflehog`) + CI gate so a new `eyJ…` literal can't land again (this is how the *new* key slipped in after the first fix).

**P0.2 — Delete leftover unauth write routes (C1)** · CORE-fe (Next API) · S
- Delete `src/app/api/save-form/route.ts` and `src/app/api/save-transition/route.ts`. Both write files with no auth. Grep `src/app/api/**/route.ts` for any other `fs.write*` / `fs.mkdir*` and remove.

**P0.3 — Gate the unauthenticated AI callback routes (X1)** · CORE-server · M — *highest new-risk item*
- `POST /api/ai/chat` (`ai-chat.routes.ts:9`), and all of `rfi-ai.routes.ts` (`app.ts:177`) and `submittal-ai.routes.ts` (`app.ts:179`) currently do service-role writes with **no auth**.
- Two callers, two fixes:
  - **User-initiated** (`/api/ai/chat` from the browser): add `requireAuth` and forward the validated user id.
  - **Machine-initiated callbacks** (Document_AI → `save-ai-review-docs`, `ai_review_status`, `saveAiReview`): guard with the **existing** `X-Internal-Secret` pattern from `internal.routes.ts:12-19` (fails closed). Then set that shared secret in Document_AI's `zepth_service_token` / `zepth_webhook_secret` config (already declared, unused, `backend/config.py:42-43`) and send it on the callback (`document_downloader.py`, `rfi_review/api_helpers.py`).
- Net: the Express AI surface becomes "user routes need a JWT, robot routes need the internal secret," consistent with the rest of the server.

### Phase 1 — Critical access control

**P1.1 — Close cross-tenant IDOR everywhere (C4)** · CORE-server · L — *biggest correctness item*
- The helper already exists and is correct: `userHasProjectAccess(requesterId, projectId)` (`server/src/utils/project-access.ts:20`, fails closed). RFI already uses it (`rfis.service.ts:117`).
- Mechanically apply the RFI pattern to every other by-id read/mutate. Confirmed-open modules: `meetings.service.ts:42`, `materials.service.ts:76`, `activities.service.ts:473` — and audit **all** `getById` in `server/src/services/*` (grep shows only 4 hits of the helper, all in rfis; everything else is unguarded).
  - Each: controller passes `req.userId` (like `rfis.controller.ts:23`); service resolves the record's `project_id` then `if (!(await userHasProjectAccess(userId, project_id))) return forbiddenResponse`.
- Make the middleware **fail closed**: `requirePermission` / `requireAnyPermission` (`permissions.middleware.ts:325-326`) and `requireModuleAccess` (`module-access.middleware.ts:19,34`) currently `next()` when `userId`/`projectId`/`clientId` are missing → deny instead. (Do this *after* the service-layer checks are in, so nothing breaks open in the meantime.)
- Frontend impact: mostly none — the fix is server-side. Watch for any list/detail call that relied on the open behavior; those should already scope by project.

**P1.2 — Make tenant-isolation tests fail loud (X2, C4 gate)** · CORE-server · M
- Rewrite `multi-tenancy.test.ts:144-160` to **assert 403** for user A hitting project B (uncomment the real assertion, drop the `[200,500]` acceptance).
- Change `rls-tenant-isolation.test.ts` reads to use the **anon/user** client, not the admin client, so it tests the actual enforcement path.
- Add one "tenant B → 403" test per module as P1.1 lands each — this is the regression net that keeps IDOR from coming back.

### Phase 2 — Should-fix hardening

**P2.1 — Rate limiting + helmet (S6)** · CORE-server · S
- Add `helmet()` globally and `express-rate-limit` on `/auth/login`, `/auth/signup`, `/auth/*reset*` in `server/src/app.ts` (add both to `server/package.json`).

**P2.2 — JWT lifetime & storage (S1)** · CORE-server + CORE-fe · L
- Server: shorten `JWT_EXPIRES_IN` (`.env.example:8`, `env.ts:14`) to hours; issue a refresh token; per-environment `JWT_SECRET`.
- Frontend: move the access token to an httpOnly cookie; drop localStorage (`authSlice.ts:124-125,176-177`) and the direct `storage.get(TOKEN_KEY)` reads scattered across components (`projects/page.tsx:242…`, `Header.tsx:219`, etc.). This unblocks S2 and N1.

**P2.3 — `requireAuth` header-only (S2)** · CORE-server · S — *after P2.2*
- Drop the `req.body.token` / `req.query.token` fallbacks (`auth.middleware.ts:16-19`) once the frontend sends the cookie/Authorization header. Query-string tokens leak via logs and Referer.

**P2.4 — Kill console noise + auth logging (S4)** · CORE-fe · S
- Add `compiler: { removeConsole: { exclude: ['error'] } }` to `next.config.js`.
- Strip the token/PII logs in `src/app/api/auth/apple-callback/route.ts` (lines 12, 22, 34, 39, 67) and delete the dead `route1.ts` duplicate.

**P2.5 — Fix error-swallowing hooks (S5)** · CORE-fe · M
- Restore the throw at `useApi.ts:83`; surface errors in `usePaginatedList.ts:64`; consolidate `useApi.ts` + `useApi-new.ts` into one. Test callers that currently read the error payload as data.

**P2.6 — Re-enable build safety (S3)** · CORE-fe · M
- Set `typescript.ignoreBuildErrors:false` and `eslint.ignoreDuringBuilds:false` (`next.config.js:16,19`); scope-exclude the seed scripts instead of globally ignoring. Expect a backlog of type/lint errors to burn down — sequence this after the noisy refactors (P2.5, P3.x) so it doesn't fight them.

**P2.7 — RLS `USING(true)` audit (S7)** · CORE-server (SQL) · M
- Audit each `USING(true)` policy (`00001_initial_schema.sql:40`; `00003`, `00030/31/33/34/36`, `00002`). Scope tenant-data tables to the user→client join. Lower real-world risk because the API uses service-role (RLS bypassed) — but the anon key is public, so any `USING(true)` on tenant data is directly readable. Do **not** rely on this instead of P1.1.

### Phase 3 — Nice-to-have / hygiene

- **P3.1** Dead code (N3) · CORE-fe · S — wire `signup_success/page.tsx:14` to the existing `resendEmail` thunk (`authSlice.ts:60`); remove stray `import {platform} from 'os'` (`authSlice.ts:9`); drop unused `@types/redux-logger`.
- **P3.2** Replace `xlsx@0.18.5` (N4) · CORE-fe · M — migrate to `exceljs`, or pin + document the advisory.
- **P3.3** Middleware validity check (N1) · CORE-fe · S — decode `exp` in `src/middleware.ts:39` (cheap); fully resolved once P2.2 moves to httpOnly cookies.
- **P3.4** God-component extraction + tests (S8) · CORE-fe · L — start with `rfis/[id]/page.tsx` (2,867), `hse-audits/[id]` (2,287), `ai/copilot/page.tsx` (1,926). Extract per-section components, add unit tests. Long-tail, do continuously.
- **P3.5** UI/date-lib consolidation (N2) · CORE-fe · L — standardize on shadcn, lazy-load Syncfusion viewers, migrate the single `moment` file to `date-fns`.
- **P3.6** Event-listener cleanup (N5) · CORE-fe · S.

### Phase 4 — Document_AI hardening (AI repo, ties off X4)

**P4.1 — Authenticate the open Document_AI endpoints (X4)** · AI · M
- `/api/drawing/*` and `/api/submittal-review/annotation*` / `/annotate-upload` (`backend/api/routes.py`) take no token. Anyone hitting `:8000` can upload drawings, run vision extraction (spends OpenAI/Gemini budget), and read/mutate annotations.
- Options: (a) require the same `UserTokenAuth` body token the chat endpoints use; (b) if these are only ever called server-to-server from Express, put them behind the shared `X-Internal-Secret` from P0.3 and never expose `:8000` publicly (network policy / firewall). Pick (b) if the frontend always proxies through Express (it does today — `agentService.ts` calls `/ai/drawing/*` via Express), (a) if any browser hits `:8000` directly.

**P4.2 — Send the internal secret on callbacks (pairs with P0.3)** · AI · S
- Populate `zepth_service_token` (`config.py:42`) and attach it as `X-Internal-Secret` on the Zepth Core-bound AI-review callbacks so P0.3's fail-closed guard passes for the robot path.

---

## 4. The AI integration seam (where the two repos meet)

This is the part the PDF didn't cover and the part most relevant to *this* working repo. Three linked problems, one coherent fix:

1. **Express side (X1):** `/api/ai/chat`, `/api/request-for-information/*`, `/api/submittal/*` do service-role writes with no auth → **P0.3**.
2. **AI side (X4):** `/api/drawing/*`, `/api/submittal-review/annotation*` on `:8000` have no auth → **P4.1**.
3. **The forwarded credential:** the user JWT travels in the request *body* (`ai-chat.service.ts:58`), so it also lands in logs and can't use header-only auth (S2).

**Unified design:**
- **User path:** browser → Express (`requireAuth`, real JWT) → Document_AI. Express validates, then forwards. Document_AI trusts Express (internal secret) rather than re-validating a body token, OR keeps validating the body token but Express guarantees it's present.
- **Robot path (callbacks both directions):** guard with one shared `X-Internal-Secret` (already implemented and fail-closed in `internal.routes.ts:12-19`; the secret slot already exists unused in Document_AI config). Never expose `:8000` to the public internet.
- **Result:** no unauthenticated service-role writes anywhere, and the AI service stops being an open side door into the tenant database.

---

## 5. Frontend (Next.js) change list — consolidated

Everything under `zepth-core-platform/src/`. Grouped by the phase that drives it.

| Change | Files | Phase |
|---|---|---|
| Delete unauth file-write API routes | `app/api/save-form/route.ts`, `app/api/save-transition/route.ts` | P0.2 |
| Move token off localStorage → httpOnly cookie; remove scattered `storage.get(TOKEN_KEY)` reads | `redux/slices/authSlice.ts:124-125,176-177,238`, `projects/page.tsx`, `projects/add/page.tsx`, `header/Header.tsx:219`, `services/countryService.ts:47`, `interceptors/index.ts:55` | P2.2 |
| `removeConsole` + strip apple-callback logging + delete `route1.ts` | `next.config.js`, `app/api/auth/apple-callback/route.ts`, `.../route1.ts` | P2.4 |
| Restore error throw; consolidate hooks; surface pagination errors | `hooks/useApi.ts:83`, `hooks/useApi-new.ts`, `hooks/usePaginatedList.ts:64` | P2.5 |
| Re-enable TS/ESLint build checks | `next.config.js:16,19` | P2.6 |
| Wire signup resend; remove stray `os` import; drop unused dep | `app/signup_success/page.tsx:14`, `redux/slices/authSlice.ts:9`, `package.json` | P3.1 |
| Replace `xlsx@0.18.5` | `package.json:106` + import sites | P3.2 |
| Middleware `exp` decode | `src/middleware.ts:39` | P3.3 |
| Extract god components + tests | `app/rfis/[id]/page.tsx` (2,867), `app/hse-audits/[id]/page.tsx` (2,287), `app/ai/copilot/page.tsx` (1,926), `app/ncr/[id]/page.tsx` (1,891) | P3.4 |
| Harden residual `.innerHTML =` in editors (C5 tail) | `app/mail/create/page.tsx:169,206,497,502`, `daily-reports/components/RichTextarea.tsx:42`, `meetings/[id]/page.tsx:118`, `meetings/create/page.tsx:135`, `transmittals/create/page.tsx:149,309` | P3.6 |
| UI/date-lib consolidation | `package.json` + component sites | P3.5 |

**Already done on the frontend (no work):** shared `SafeHtml` (`components/common/SafeHtml.tsx`) adopted at 18 sites (C5 core); `report/page.tsx` error handling (N3 partial).

**AI frontend surface (context for anyone touching AI features):** all AI calls go through `services/agentService.ts` / `geminiAnnotationService.ts` / `aiReviewDocsService.ts` → Express `/ai/*`. Main UIs: `app/ai/copilot/page.tsx`, `components/ai/FloatingCopilot.tsx` (app-wide FAB), `ReviewPipelinePanel.tsx`, `AiSubmittalReviewSection.tsx` + `AiAnnotationViewer.tsx` (Syncfusion PDF + AI overlays), `AiRfiReviewSection.tsx`. When P2.2 moves auth to cookies, these services stop hand-forwarding the token in the body — coordinate with P0.3's Express-side change so the JWT-in-body seam is retired in one motion.

---

## 6. Suggested sequencing

```
Week 0 (hours):   P0.1 rotate+scrub key · P0.2 delete write routes · P0.3 gate AI callbacks
Week 1:           P1.1 IDOR rollout ──┬── P1.2 fail-loud tenant tests (in lockstep, per module)
                  P2.1 helmet+ratelimit (parallel, cheap)
Week 2:           P2.2 JWT/storage ── P2.3 header-only auth ── P4.1/P4.2 AI-service auth (one seam, §4)
Week 3:           P2.4 console · P2.5 hooks · P2.6 build safety · P2.7 RLS audit
Ongoing:          P3.x hygiene · P3.4 god-component extraction + tests
```

**Rationale:** P0 stops active bleeding (a live god-mode key + open write endpoints). P1 fixes the highest-impact *correctness* class (cross-tenant data leak) with its test net in lockstep so it can't regress — exactly how the *first* remediation let a new key and new IDOR-adjacent gaps slip back in. §4 (P2.2/2.3 + P4.x) is deliberately done as one unit because the JWT-in-body seam, the open AI callbacks, and the open Document_AI endpoints are the same problem viewed from three files.

---

## 7. Open decisions to confirm before starting

1. **Document_AI network exposure:** is `:8000` ever hit directly by a browser, or always proxied through Express? Determines P4.1 option (a) vs (b).
2. **Callback direction of record:** AI review results currently write to the **legacy PHP** API; the Zepth Core `rfi-ai`/`submittal-ai` routes exist but aren't the active callback target. Confirm which platform is the intended destination before wiring P0.3's internal secret.
3. **JWT migration blast radius:** moving off localStorage (P2.2) touches many components that read the token directly — confirm appetite for a single coordinated change vs. a compatibility shim.
4. **History scrub coordination:** `git filter-repo` rewrites history for all clones — schedule with the team.
```
