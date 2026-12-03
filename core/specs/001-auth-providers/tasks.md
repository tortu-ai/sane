# Tasks: Multi-Provider Login (Auth Providers)

**Input**: Design documents from `/specs/001-auth-providers/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/auth-api.md, quickstart.md

**Tests**: MANDATORY (Constitution II — auth code carries a 100% coverage floor). Test tasks are included in every story phase.

**Organization**: Grouped by user story; each story is independently implementable and testable.

## Phase 1: Setup

**Purpose**: Dependency, configuration, and schema groundwork

- [x] T001 Add `authlib` to backend dependencies in `backend/pyproject.toml` (+ `uv lock`) — ADR_S0009 "OAuth Client: Authlib" is already Accepted (2026-06-17) in sane-dev/adr/; the placeholder draft sub-task is obsolete (per research.md R1)
- [x] T002 Add auth provider settings to `backend/app/config.py`: `AUTH_PASSWORD_ENABLED`, `AUTH_GOOGLE_ENABLED/_CLIENT_ID/_CLIENT_SECRET`, `AUTH_MICROSOFT_ENABLED/_CLIENT_ID/_CLIENT_SECRET`, `AUTH_MICROSOFT_ACCOUNT_TYPES` (personal|work_school|both, default personal), `AUTH_MAGIC_LINK_ENABLED`, `MAGIC_LINK_PROVIDER` (default resend), `RESEND_API_KEY`, `EMAIL_FROM`, `MAGIC_LINK_EXPIRE_MINUTES` (default 15) + startup validation per data-model.md (at-least-one-method, credentials-required-in-prod)
- [x] T003 [P] Update `.env.example` and `docker-compose` env passthrough for the new settings in `backend/.env.example`, `docker-compose.yml`

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Schema + shared services every story depends on

- [x] T004 Modify `backend/app/auth/models.py`: make `User.hashed_password` nullable; add `ExternalIdentity` (UNIQUE(provider, subject), FK users CASCADE) and `MagicLinkToken` (token_hash unique, expires_at, used_at) per data-model.md
- [x] T005 Create Alembic migration for users.hashed_password nullable + external_identities + magic_link_tokens in `backend/alembic/versions/`
- [x] T006 Extend `backend/app/auth/service.py`: `create_user(password optional)`, `get_or_create_user_by_verified_email()` with identity-first lookup and auto-link semantics (research.md R5); password verify treats NULL hash as refusal with the standard neutral 401
- [x] T007 Add `GET /api/v1/auth/providers` endpoint + `ProvidersResponse` schema in `backend/app/auth/router.py`, `backend/app/auth/schemas.py` (contracts/auth-api.md)
- [x] T008 [P] Foundational tests in `backend/tests/auth/test_providers_endpoint.py` and `backend/tests/auth/test_account_linking.py`: providers reflect config flags; nullable-password user refused on password login (neutral message); get-or-create-or-link unit coverage
- [x] T009 [P] Rework login page to render methods from `GET /providers` in `frontend/app/login/page.tsx` + API call in `frontend/lib/api/client.ts` (buttons/forms appear only for enabled methods; notice query-param messages rendered)

**Checkpoint**: Foundation ready — user stories can proceed

## Phase 3: User Story 1 — Sign in with Google (P1) 🎯 MVP

**Goal**: Full Google OIDC round trip with create-or-link and existing session issuance

**Independent Test**: quickstart.md Scenarios 2–3 (fresh account, re-login, cross-method link)

- [x] T010 [US1] Create Authlib provider registry with Google OIDC config (PKCE S256, scopes openid email profile, `email_verified` required) in `backend/app/auth/oauth.py` (research.md R1/R2)
- [x] T011 [US1] Implement `GET /oauth/{provider}/authorize` with Fernet-sealed `oauth_state` cookie (state, code_verifier, provider, next; 10-min) in `backend/app/auth/oauth.py` + mount in `backend/app/auth/router.py` (research.md R6)
- [x] T012 [US1] Implement `GET /oauth/{provider}/callback`: state verify, token exchange, ID-token validation, verified-email gate, get-or-create-or-link, `create_session()`, **`next` read from sealed cookie only, callback-query `next` ignored, app-relative re-validation rejecting absolute/scheme-relative/ambiguous separators** (FR-014), redirect with notices per contracts/auth-api.md in `backend/app/auth/oauth.py`
- [x] T013 [P] [US1] Backend tests with mocked provider (respx/httpx mock + signed test JWKS): happy path new user, existing-email link, cancelled consent, tampered state, unverified email, disabled provider 404, **callback-query `next` is ignored in favor of sealed-cookie `next`, absolute/scheme-relative/ambiguous `next` rejected to `/login?notice=oauth_invalid`** (FR-014), in `backend/tests/auth/test_oauth_google.py`
- [x] T014 [P] [US1] Add "Continue with Google" button + redirect handling + notice messages on `frontend/app/login/page.tsx`
- [x] T015 [US1] Sign-in event logging (`auth.login method=google outcome=...`, no secrets) in `backend/app/auth/oauth.py` (FR-011)

**Checkpoint**: Google sign-in fully functional — MVP deliverable

## Phase 4: User Story 2 — Magic link sign-in (P2)

**Goal**: Passwordless email login with pluggable sender (Resend default)

**Independent Test**: quickstart.md Scenarios 4–5 (happy path, reuse, expiry, enumeration)

- [x] T016 [US2] Create `MagicLinkProvider` ABC + provider selection from config in `backend/app/auth/email/__init__.py`
- [x] T017 [P] [US2] Implement Resend provider (httpx POST api.resend.com/emails, bearer auth) in `backend/app/auth/email/resend.py` and dev `console` provider (log link, non-prod only) in `backend/app/auth/email/console.py`
- [x] T018 [US2] Implement token service: issue (`secrets.token_hex(32)`, SHA-256 at rest, 15-min, invalidate prior unexpired for email) + atomic claim per data-model.md in `backend/app/auth/magic_link.py`
- [x] T019 [US2] Implement `POST /magic-link/request` (always-202 neutral; rate-limit per FR-013 = ≤5/email/hour + ≤20/IP/hour, exceedance returns identical 202, no `Retry-After`; delivery failure logged not leaked) and `POST /magic-link/verify` (200+session / neutral 401) per contracts/auth-api.md in `backend/app/auth/router.py` + schemas in `backend/app/auth/schemas.py`
- [x] T020 [P] [US2] Backend tests: happy path, reuse refusal, expiry refusal, newest-invalidates-prior, registered-vs-unregistered byte-identical 202s, provider failure neutrality, disabled-method 404, **rate-limit exceedance returns identical 202 with no `Retry-After`** (FR-013), in `backend/tests/auth/test_magic_link.py`
- [x] T021 [P] [US2] Frontend: email form on `frontend/app/login/page.tsx`, "check your email" page at `frontend/app/auth/check-email/page.tsx`, verify landing (POSTs token, friendly error + re-request form) at `frontend/app/auth/verify/page.tsx`
- [x] T022 [US2] Sign-in event logging for magic-link outcomes (no token values) in `backend/app/auth/magic_link.py`

**Checkpoint**: Magic link independently functional

## Phase 5: User Story 3 — Sign in with Microsoft (P3)

**Goal**: Microsoft OIDC with configurable account types (default personal-only)

**Independent Test**: quickstart.md Scenario 6 (personal OK; work/school refused under default config)

- [x] T023 [US3] Add Microsoft provider config: authority by `AUTH_MICROSOFT_ACCOUNT_TYPES` (consumers/organizations/common) + `tid` claim enforcement + email-claim-required in `backend/app/auth/oauth.py` (research.md R3)
- [x] T024 [P] [US3] Backend tests: personal happy path, work/school refusal under `personal`, acceptance under `both`, `tid` spoof rejection, missing-email rejection in `backend/tests/auth/test_oauth_microsoft.py`
- [x] T025 [P] [US3] Add "Continue with Microsoft" button + rejected-account notice on `frontend/app/login/page.tsx`

**Checkpoint**: All four methods live

## Phase 6: Polish & Cross-Cutting

- [x] T026 [P] Enumeration sweep test across all surfaces (password, magic-link request, OAuth notices — indistinguishable responses, SC-005; **rate-limit exceedance on `/magic-link/request` returns byte-identical 202 with no `Retry-After` and no timing distinguisher**, FR-013) in `backend/tests/auth/test_enumeration.py`
- [x] T027 [P] Config-toggle matrix test (each method disabled → absent from /providers, direct flows refused; at-least-one validation) in `backend/tests/auth/test_method_config.py`
- [x] T028 Drive auth module to 100% coverage (`COVERAGE_CORE=sysmon uv run pytest --cov=app`) and fix gaps in `backend/tests/auth/`
- [x] T029 [P] Frontend gates: `pnpm tsc --noEmit && pnpm build`; verify login-page states for all 4 methods in `frontend/`
- [x] T030 [P] Update `docs/SECURITY.md` control rows + `backend/.env.example` to final shape (Microsoft account-type toggle; newest-invalidates)
- [x] T031 Run quickstart.md Scenarios 1–7 end-to-end and record results in `specs/001-auth-providers/quickstart.md` (append results section)
- [ ] T032 Open HITL gate: SEC + QAE review package (auth change — Constitution III); verify reference to ADR_S0009 (already Accepted 2026-06-17 in sane-dev/adr/); merge only after approval

## Dependencies

- Phase 1 → Phase 2 → (Phases 3, 4, 5 independent of each other) → Phase 6
- US1 (Phase 3) depends only on Foundational; US2 (Phase 4) shares nothing with US1; US3 (Phase 5) reuses the oauth.py engine from US1 (T010–T012) — *only* story-to-story dependency: T023 needs T010's registry
- T032 is last — gate before merge

## Parallel Execution Examples

- Phase 2: T008 (tests) ∥ T009 (frontend) after T004–T007
- Phase 3: T013 ∥ T014 once T010–T012 land
- Phases 4 and 5 can run as parallel tracks after Phase 3 (different files; US3 touches only oauth.py provider config + its own tests)
- Phase 6: T026, T027, T029, T030 all parallel; T028 after them; T031–T032 last

## Implementation Strategy

MVP = Phases 1–3 (Google sign-in shippable alone). Then US2 and US3 as independent
increments, polish gate last. Each checkpoint leaves the suite green and the app
deployable.

## Completion Evidence (verified 2026-07-11, branch 006-page-view-socket)

Package renamed `app` → `sane_core` (v0.6.0); all paths below translated accordingly.

- **T001** `authlib>=1.3.2` present in `backend/pyproject.toml` (ADR_S0009); resolved in `uv.lock`. (Note: ID-token verification is implemented with `joserfc` + `cryptography` Fernet already in-tree; Authlib is declared per ADR.)
- **T002/T004/T005/T007** Settings, nullable-password + `ExternalIdentity` + `MagicLinkToken` models, migration `20260617_1652_fee5648aabcb`, `/providers` endpoint + schema all in place; `alembic upgrade head` clean on a fresh SQLite DB.
- **T003/T030** `.env.example` carries all auth-provider vars; `docs/SECURITY.md` has OAuth / magic-link / audit-log control rows.
- **T006/T010–T015 (US1 Google)** oauth.py registry + authorize/callback with Fernet-sealed state, PKCE S256, sealed-cookie-only `next` (FR-014), verified-email gate, event logging — 100% covered.
- **T016–T022 (US2 magic link)** provider ABC + Resend + console senders, token issue/claim (SHA-256 at rest, newest-invalidates, atomic claim), rate limiter (FR-013), always-202 request + neutral 401 verify — 100% covered.
- **T023–T025 (US3 Microsoft)** account-type authority selection + `tid` predicate + email gate; disabled-by-default (button hidden, direct flow 404).
- **T008/T009/T013/T014/T020/T021/T024/T025/T026/T027/T029** Frontend login page renders methods from `/providers` (OAuth buttons, magic-link form, notices); `check-email` + `verify` pages present. `pnpm tsc --noEmit` exit 0 (build skipped — owned by parallel Next-15 lane).
- **T028** `COVERAGE_CORE=sysmon uv run python -m pytest --cov=sane_core.auth` → 702 stmts, 0 missed, **100%** across all 12 auth files.
- **GATES** Full backend suite **509 passed** (floor held); `ruff check .` → All checks passed.
- **T031** Live smoke recorded in `quickstart.md` (Smoke Results section): providers JSON, Google authorize 302→accounts.google.com w/ PKCE, Microsoft 404 when disabled, magic-link request→verify→session→reuse-401 round trip via console sender.
- **T032** OPEN — HITL SEC + QAE review gate is a human step for the orchestrator; not self-approved.
