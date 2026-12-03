# Implementation Plan: Multi-Provider Login (Auth Providers)

**Branch**: `001-auth-providers` | **Date**: 2026-06-12 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-auth-providers/spec.md`

## Summary

Add three default-on login methods alongside the existing email+password flow: Google
OAuth (OIDC), Microsoft OAuth (personal accounts only, Entra `consumers` endpoint), and
email magic links sent through a pluggable provider defaulting to Resend. All methods
converge on the existing server-side session (httpOnly cookie). Technical approach:
Authlib-driven OAuth authorization-code + PKCE flows (one new dependency, ADR_S0009 Accepted),
Microsoft account types configurable (`personal` default / `work_school` / `both`),
plus two new tables (`external_identities`, `magic_link_tokens`) and one
nullable-password change to `users`.

## Technical Context

**Language/Version**: Python 3.11 (backend), TypeScript strict / React 19 (frontend)

**Primary Dependencies**: FastAPI, Pydantic v2, SQLAlchemy 2.0 async, Alembic, pyjwt,
cryptography, httpx (existing) + **Authlib (new — ADR_S0009 Accepted 2026-06-17)**;
Next.js 15 App Router, shadcn/ui, React Hook Form + Zod

**Storage**: SQLite (dev) / PostgreSQL (prod) via async SQLAlchemy; new Alembic
migration for `external_identities`, `magic_link_tokens`, `users.hashed_password`
nullable

**Testing**: pytest + pytest-asyncio with `COVERAGE_CORE=sysmon`; 100% coverage
required (auth module); frontend `tsc --noEmit` + `pnpm build`

**Target Platform**: Docker (linux), self-hosted; dev on macOS

**Project Type**: Web application (backend + frontend)

**Performance Goals**: Magic-link email dispatched <5s after request (SC-002: arrival
<60s for 95%); OAuth round trip adds no measurable latency beyond provider redirects

**Constraints**: One new runtime dependency (Authlib) covered by ADR_S0009 (Constitution
V); no JWT for local sessions; httpOnly cookie session reused as-is; no user
enumeration on any surface; secrets/tokens never logged

**Scale/Scope**: Single-operator instances (Sane) + scaffolded SANE apps; 4 login
methods; ~6 new endpoints; 2 new tables; login page rework

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
|---|---|---|
| I. Phase-Gated Delivery | ✅ PASS | Feature flows spec → plan → tasks → implement with gates; ships only when tests green + QAE approval |
| II. Tests Are the Definition of Done | ✅ PASS | Auth code → 100% coverage floor; tasks will include test tasks per story (template mandates) |
| III. Security Baseline Is Non-Negotiable | ✅ PASS (HITL required) | PKCE + `state` on both OAuth flows; verified emails only; magic link single-use/15-min/SHA-256 at rest; no secret logging. **This change touches auth → SEC + QAE review and a HITL gate are mandatory before merge** |
| IV. Contract-Driven Integration | ✅ PASS | All new endpoints return Pydantic v2 models; Sane App Contract untouched; `/api/v1/auth/*` additions documented in contracts/ |
| V. Stack Discipline | ✅ PASS | One new dependency (Authlib) — ADR_S0009 (Accepted 2026-06-17 in sane-dev/adr/); no NextAuth/Lucia — backend owns auth; UUID PKs + `updated_at` on new tables |

**Post-design re-check (after Phase 1)**: ✅ PASS — data model and contracts introduce
no violations; no Complexity Tracking entries needed.

## Project Structure

### Documentation (this feature)

```text
specs/001-auth-providers/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/
│   └── auth-api.md      # Phase 1 output
├── checklists/
│   └── requirements.md  # Spec quality checklist (complete)
└── tasks.md             # Phase 2 output (/speckit-tasks — NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
backend/
├── app/
│   ├── auth/
│   │   ├── models.py        # MODIFY: User.hashed_password nullable; ADD ExternalIdentity, MagicLinkToken
│   │   ├── service.py       # MODIFY: create_user(password optional), get_or_create_by_verified_email
│   │   ├── router.py        # MODIFY: mount new sub-routers; /providers endpoint
│   │   ├── schemas.py       # MODIFY: provider list, magic-link request/verify schemas
│   │   ├── oauth.py         # NEW: Authlib provider registry (Google + Microsoft authority-by-config) + callback account linking
│   │   ├── magic_link.py    # NEW: token issue/verify service
│   │   └── email/
│   │       ├── __init__.py  # NEW: MagicLinkProvider ABC + registry/config selection
│   │       └── resend.py    # NEW: Resend implementation (httpx POST, no SDK)
│   └── config.py            # MODIFY: provider credentials + enable flags + email provider selection
├── alembic/versions/        # NEW migration: external_identities, magic_link_tokens, users.hashed_password nullable
└── tests/auth/              # NEW: oauth flow tests (mocked provider), magic link tests, enumeration tests, config-disable tests

frontend/
├── app/login/               # MODIFY: provider buttons + magic-link form driven by GET /providers
├── app/auth/                # NEW: magic-link "check your email" + verify landing routes
└── lib/api/client.ts        # MODIFY: auth provider + magic-link calls
```

**Structure Decision**: Existing web-app layout (backend/ + frontend/) is reused; all
auth work stays inside `backend/app/auth/` and the login surfaces of the frontend.

## Complexity Tracking

> No Constitution Check violations — table intentionally empty.
