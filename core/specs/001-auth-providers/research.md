# Research: Multi-Provider Login

**Feature**: 001-auth-providers | **Date**: 2026-06-12

## R1 — OAuth client implementation: library (Authlib)

**Decision**: Use **Authlib** (`authlib`, Starlette/FastAPI integration) for the OIDC
authorization-code + PKCE flows. Provider registry in `backend/app/auth/oauth.py`
declares Google + Microsoft; Authlib handles state, PKCE, token exchange, ID-token
validation (JWKS fetch/rotation, `iss`/`aud`/`exp`). Covered by ADR_S0009 (Accepted
2026-06-17 in sane-dev/adr/) per Constitution V (HPO directive 2026-06-12: don't
reinvent the wheel — commodity OAuth
client plumbing is not differentiating; Sane's custom auth surface is SSO issuance,
where Sane is the IdP).

**Rationale**: Auth handshakes are where battle-tested code earns its keep — the
failure modes (state validation, JWKS rotation, audience confusion) are catastrophic
and subtle. Authlib is the de facto OAuth/OIDC client for the FastAPI ecosystem,
actively maintained, and reduces our custom surface to provider configs + the
account-linking logic that is genuinely ours.

**Alternatives considered**: hand-rolled httpx + PyJWKClient (rejected by HPO:
reinvents the wheel; original draft optimized for zero-deps over robustness);
httpx-oauth (smaller but less complete/maintained); NextAuth on the frontend
(rejected: Constitution V explicitly forbids — backend owns auth).

**Follow-up**: ADR_S0009 "OAuth Client: Authlib" is Accepted (2026-06-17) in
sane-dev/adr/ — no further ADR work required before implementation merge.

## R2 — Google OIDC specifics

**Decision**: Standard OIDC code flow against `https://accounts.google.com`:
authorize at `/o/oauth2/v2/auth`, token at `https://oauth2.googleapis.com/token`, JWKS
at `https://www.googleapis.com/oauth2/v3/certs`. Scopes `openid email profile`.
Require `email_verified == true` in the ID token; reject otherwise (FR-003).

**Rationale**: Google supplies `email_verified` directly in the ID token; no userinfo
round trip needed. PKCE (S256) is supported and recommended even for confidential
clients.

**Alternatives considered**: userinfo-endpoint flow (unnecessary extra request);
Google Identity Services JS SDK (frontend-owned auth, violates Constitution V).

## R3 — Microsoft account-type enforcement (configurable)

**Decision**: Account types accepted are configuration:
`AUTH_MICROSOFT_ACCOUNT_TYPES ∈ {personal, work_school, both}`, **default `personal`**.
The setting selects the Entra authority — `consumers` / `organizations` / `common`
respectively — for authorize, token, and JWKS endpoints. App-side defense in depth on
the ID token `tid` claim: `personal` requires `tid ==
9188040d-6c67-4c5b-b112-36a304b66dad` (the fixed consumer-tenant ID); `work_school`
requires `tid !=` that value; `both` accepts either. Email claim must be present and
treated per-tenant-type for verified-ness; tokens without an email claim are rejected.

**Rationale**: HPO directive 2026-06-12 — operators choose which Microsoft account
types their app accepts. Authority selection pushes most rejection to Microsoft's own
UI; the `tid` check makes enforcement provable in our tests regardless of
configuration (US3 scenario 2).

**Alternatives considered**: hard-coded `consumers` (original decision — superseded by
configurability request); `common` always + app-side-only filtering (puts all
rejection logic on us and shows users a confusing consent flow before refusal).

## R4 — Magic-link token + delivery design

**Decision**: Token = `secrets.token_hex(32)`; DB stores SHA-256 hash, email, expiry
(15 min), `used_at`. Verify endpoint consumes atomically (single UPDATE ... WHERE
used_at IS NULL AND expires_at > now). Delivery through `MagicLinkProvider` ABC with
`async send(to: str, link: str) -> None`; provider chosen by `MAGIC_LINK_PROVIDER` env
(default `resend`). Resend implementation is a single `httpx.AsyncClient` POST to
`https://api.resend.com/emails` with `Authorization: Bearer $RESEND_API_KEY` — no SDK.
A `console` provider (logs the link in dev only) ships for local development and tests.
Issuing a new link **invalidates all prior unexpired links** for that email (industry
pattern — Slack/Notion style; one live link at a time).

**Rationale**: Mirrors the existing session-token pattern (raw value never at rest);
matches Constitution III verbatim; ABC satisfies FR-007 pluggability; Resend's REST
API is one endpoint, so the SDK adds nothing; newest-invalidates simplifies reasoning
and limits exposure to exactly one live token per email.

**Alternatives considered**: Resend Python SDK (new dep, ADR); SMTP via aiosmtplib
(new dep; SMTP can be added later as another provider); signed JWT links (violates
"never JWT for local auth" spirit; revocation harder).

## R5 — Account linking model

**Decision**: `external_identities` table keyed by (`provider`, `subject`) unique,
FK→users. On OAuth callback: match identity → log in; else match user by normalized
verified email → link new identity; else create user (hashed_password NULL) + identity.
Magic link: match by email → log in; else create user. Password users keep their hash;
`User.hashed_password` becomes nullable for OAuth/magic-link-born accounts.

**Rationale**: Provider `sub` is the only stable key (emails can change at the
provider); email is the cross-method join per FR-004. Auto-link on verified email is
the ratified default (spec Assumptions).

**Alternatives considered**: separate accounts per method + manual merge (rejected:
violates FR-004); storing provider refresh tokens (rejected: not needed for sign-in;
reduces secret surface — Connections Hub owns delegated API access separately).

## R6 — CSRF/state handling for OAuth redirects

**Decision**: Short-lived (10 min) signed-cookie approach: before redirect, set an
httpOnly `oauth_state` cookie containing `state`, `code_verifier` (PKCE), `provider`,
and `next` path, sealed with Fernet using the existing secret-key machinery; verify and
clear on callback. No DB table needed.

**Rationale**: Stateless, survives multi-worker deployments without sticky sessions,
uses existing `cryptography` Fernet; the callback rejects tampered/replayed values
(FR-012, SC-005).

**Alternatives considered**: DB-backed state table (works but adds a table + sweep for
something 10-minutes-lived); server-side cache (no Redis in stack).

## R7 — Login page method discovery

**Decision**: `GET /api/v1/auth/providers` returns the enabled method list (from
pydantic-settings flags: `AUTH_GOOGLE_ENABLED`, etc. — enabled methods also require
their credentials to be configured). The login page renders buttons/forms from this
response (SC-006: config change, no code change). Config validation enforces "at least
one method enabled" at startup (spec Assumptions).

**Rationale**: Keeps frontend dumb and config single-sourced in the backend; matches
"all API calls through lib/api/client.ts".

**Alternatives considered**: build-time env on the frontend (drifts from backend
truth; violates single source).

---

All Technical Context unknowns resolved — no NEEDS CLARIFICATION remain.
