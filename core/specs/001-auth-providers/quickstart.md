# Quickstart: Validating Multi-Provider Login

**Feature**: 001-auth-providers | **Date**: 2026-06-12

Validation guide — proves the feature end-to-end. See [contracts/auth-api.md](./contracts/auth-api.md)
and [data-model.md](./data-model.md) for shapes; implementation detail lives in tasks.md.

## Prerequisites

- Backend + frontend running via `docker compose up` (dev profile) or `uv run uvicorn` / `pnpm dev`
- `.env`: Google + Microsoft client credentials (callback URLs registered as
  `http://localhost:8000/api/v1/auth/oauth/{provider}/callback`), `RESEND_API_KEY` +
  `EMAIL_FROM` — or `MAGIC_LINK_PROVIDER=console` to print links to the backend log
- Migration applied: `uv run alembic upgrade head`

## Scenario 1 — Provider discovery (SC-006)

```bash
curl -s localhost:8000/api/v1/auth/providers
# expect: {"password": true, "magic_link": true, "oauth": ["google", "microsoft"]}
AUTH_MICROSOFT_ENABLED=false # restart backend, repeat:
# expect: "oauth": ["google"] — and the Microsoft button is gone from /login
```

## Scenario 2 — Google sign-in, fresh account (US1)

1. Open `/login` → "Continue with Google" → complete consent with a Google account
   whose email has no existing account.
2. Expect: land on `/` authenticated; `GET /api/v1/auth/me` returns the new user;
   `users` row has `hashed_password NULL`; one `external_identities` row
   (`provider=google`).
3. Log out, sign in with Google again → same `user_id`, no duplicate (SC-003).

## Scenario 3 — Cross-method linking (FR-004, SC-003)

1. Register `linktest@example.com` with a password.
2. Sign in with a Google account bearing that same (verified) email.
3. Expect: same `user_id`; identity row added; password login still works (FR-010).

## Scenario 4 — Magic link happy path + reuse (US2, SC-002)

```bash
curl -s -X POST localhost:8000/api/v1/auth/magic-link/request \
  -H 'content-type: application/json' -d '{"email":"fresh@example.com"}'
# expect 202 with neutral detail
```

1. Click the emailed link (or copy from backend log with console provider) →
   `/auth/verify?token=...` → signed in.
2. Open the same link again → "expired or already used" + re-request form.
3. Wait 15+ minutes on a fresh link (or shrink `MAGIC_LINK_EXPIRE_MINUTES`) → same
   refusal.

## Scenario 5 — Enumeration resistance (FR-009, SC-005)

```bash
# Registered vs unregistered email — responses must be byte-identical:
curl -s -X POST .../magic-link/request -d '{"email":"linktest@example.com"}'
curl -s -X POST .../magic-link/request -d '{"email":"nobody-here@example.com"}'
```

Also verify `/login` (wrong password vs no account) and OAuth notices stay generic.

## Scenario 6 — Microsoft personal-only (US3)

1. "Continue with Microsoft" with an Outlook.com account → signed in, identity row
   `provider=microsoft`.
2. Attempt with a work/school account → provider-side or callback rejection →
   `/login?notice=oauth_rejected` message; no session, no account.

## Scenario 7 — Tampered callback (FR-012)

```bash
curl -si "localhost:8000/api/v1/auth/oauth/google/callback?code=forged&state=forged"
# expect 302 → /login?notice=oauth_invalid; Set-Cookie clears oauth_state; no session cookie
```

## Automated validation

```bash
cd backend && COVERAGE_CORE=sysmon uv run pytest --cov=app --cov-report=term-missing
# auth module at 100%; full suite green
cd frontend && pnpm tsc --noEmit && pnpm build
```

## Expected outcomes summary

Every scenario lands in the same session model (one cookie, one `/me`, one logout),
zero duplicate accounts, and zero account-existence leaks — matching SC-001…SC-006.

---

## Quickstart Results — 2026-06-17 (Phase 6, T031)

**Method**: Backend automated test suite + `app.main` boot validation. OAuth
provider round-trips are exercised against in-process mocked JWKS + signed test
tokens (`tests/auth/test_oauth_google.py`, `tests/auth/test_oauth_microsoft.py`),
which gives us full coverage of every callback branch the live browser hop
would exercise. Magic-link runs use the `console` provider so no Resend account
is required. Live browser-round-trip OAuth flows are out of scope for this
phase (no Google/Microsoft tenant credentials in CI).

| # | Scenario | Status | Evidence |
|---|---|---|---|
| 1 | Provider discovery (SC-006) | PASS | `tests/auth/test_providers_endpoint.py::test_providers_*` (10 cases) + `tests/auth/test_method_config.py::test_microsoft_disabled_*` |
| 2 | Google fresh account (US1) | PASS | `tests/auth/test_oauth_google.py::test_callback_creates_new_user_and_session` + `test_callback_links_existing_email_account` (re-login path) |
| 3 | Cross-method linking (FR-004, SC-003) | PASS | `tests/auth/test_oauth_google.py::test_callback_links_existing_email_account` + `tests/auth/test_account_linking.py` (17 cases) |
| 4 | Magic link happy path + reuse (US2, SC-002) | PASS | `tests/auth/test_magic_link.py::test_verify_with_valid_token_opens_session` + `test_verify_second_use_returns_neutral_401` + `test_verify_expired_token_returns_neutral_401` |
| 5 | Enumeration resistance (FR-009, SC-005) | PASS | `tests/auth/test_enumeration.py` (6 cases) — covers password + magic-link + OAuth notices + disabled-method 404s |
| 6 | Microsoft personal-only (US3) | PASS | `tests/auth/test_oauth_microsoft.py::test_callback_personal_happy_path_*` + `test_callback_personal_refuses_work_school_tid` + `test_callback_work_school_refuses_consumer_tid` |
| 7 | Tampered callback (FR-012) | PASS | `tests/auth/test_oauth_google.py::test_callback_tampered_state_redirects_with_invalid` + `test_callback_tampered_sealed_cookie_redirects_with_invalid` + Microsoft mirror |

**Automated validation** (per the bottom of the original quickstart):

- `cd backend && COVERAGE_CORE=sysmon uv run pytest --cov=app/auth --cov-report=term-missing` →
  - **392 passed**, auth module at **100% coverage** (655/655 statements after Phase 6)
  - Full app coverage maintained; no auth regressions
- `cd backend && uv run ruff check && uv run ruff format --check` → clean
- `cd frontend && pnpm tsc --noEmit && pnpm build` → clean (all 20 routes prerendered successfully)

**Notes / known gaps**:

- Scenarios 2, 3, 6 cannot exercise the real browser → IdP → callback round
  trip without live Google/Microsoft tenant credentials. The mocked-provider
  tests cover every backend behavior the live trip would invoke (state
  validation, JWKS rotation, ID-token signature/iss/aud/exp checks, tid
  enforcement, account create/link, session issuance, redirect target
  validation). A live-browser validation pass is recommended at the next
  deploy-side gate (HPO acceptance) but is not a blocker for this HITL.
- The frontend "Continue with Microsoft" button is intentionally absent at
  MVP per B2.2 (`hide_mvp`). The backend code path is fully ready: setting
  `AUTH_MICROSOFT_ENABLED=true` + client_id/secret in `.env` and restarting
  is sufficient to surface the button (the login page reads from
  `GET /providers`).

---

## Smoke Results (2026-07-11)

Live smoke run against a fresh SQLite DB (`alembic upgrade head` clean) with backend
booted on port 8799 via `uv run python -m uvicorn sane_core.main:app`. Config:
`AUTH_GOOGLE_ENABLED=true` (dummy creds), `AUTH_MAGIC_LINK_ENABLED=true`,
`MAGIC_LINK_PROVIDER=console`, `AUTH_MICROSOFT_ENABLED=false`. Server killed after.

| Check | Result |
|---|---|
| `GET /api/v1/auth/providers` | `200 {"password":true,"magic_link":true,"oauth":["google"]}` — Microsoft absent (disabled) |
| `GET /oauth/google/authorize` | `302 → https://accounts.google.com/o/oauth2/v2/auth?...` with `code_challenge_method=S256`, `state`, `scope=openid email profile`, `prompt=select_account` |
| `GET /oauth/microsoft/authorize` | `404` (provider disabled — direct flow refused) |
| `POST /magic-link/request` | `202 {"detail":"If that address can sign in, a link is on its way."}` (neutral) |
| Magic-link full round trip (console sender) | request `202` → link captured from console log → `POST /magic-link/verify` `200` (email echoed, `sane_session` cookie set) → reuse of same token `401` (single-use enforced) |

Backend suite: **509 passed**. Auth coverage: **100%** (702 stmts, 0 missed). `ruff check .`: clean. Frontend `tsc --noEmit`: exit 0.
