# API Contract: Auth Providers

**Feature**: 001-auth-providers | **Base**: `/api/v1/auth` | **Date**: 2026-06-12

All responses are Pydantic v2 models; errors are `HTTPException` `{"detail": "..."}`.
Existing endpoints (`/register`, `/login`, `/logout`, `/me`) are unchanged.

## GET /providers

Login-page discovery of enabled methods. Public.

**200** `ProvidersResponse`:

```json
{
  "password": true,
  "magic_link": true,
  "oauth": ["google", "microsoft"]
}
```

Only effectively-enabled methods appear (flag AND credentials). Disabled OAuth
providers are absent from `oauth`.

## GET /oauth/{provider}/authorize

Begin OAuth flow. `provider ∈ {google, microsoft}`. Public.

Query: `next` (optional, app-relative path for post-login redirect; absolute URLs
rejected).

**Behavior**: generates `state` + PKCE `code_verifier`/`code_challenge` (S256), seals
them (with `provider` and `next`) into a Fernet-encrypted httpOnly `oauth_state`
cookie (10-min max-age), then **302** to the provider's authorization URL.

**404** if provider unknown or disabled.

## GET /oauth/{provider}/callback

Provider redirect target. Public.

Query: `code`, `state` (success) or `error`, `error_description` (provider failure).

**Behavior** (success path): verify `state` against sealed cookie; exchange `code`
(with `code_verifier`) for tokens; verify ID token signature (JWKS), `iss`, `aud`,
`exp`; require verified email (R2/R3 rules; Microsoft additionally `tid` check per
`AUTH_MICROSOFT_ACCOUNT_TYPES` — default personal-only); get-or-create-or-link user
(R5); `create_session()`; clear `oauth_state` cookie; **302** to `next` (default `/`)
with session cookie set.

**Open-redirect prevention (FR-014)**: `next` is read **only** from the sealed
`oauth_state` cookie (where the authorize endpoint placed it) and re-validated as
an app-relative path at use time. Any `next` value present in the callback query
string is ignored. Absolute URLs, scheme-relative URLs (`//evil.example`), and
paths containing `\` or other ambiguous separators are rejected → **302**
`/login?notice=oauth_invalid` with no session created.

**Failure paths** (all: no session, no account, cookie cleared):
- provider `error` (e.g. consent denied) → **302** `/login?notice=oauth_cancelled`
- state mismatch / missing / expired cookie → **302** `/login?notice=oauth_invalid`
- unverified email / org Microsoft account → **302** `/login?notice=oauth_rejected`

(Redirects rather than JSON because the user-agent is mid-navigation; notices map to
friendly login-page messages — FR-012, US3.2.)

## POST /magic-link/request

Request a sign-in link. Public. Issuing invalidates prior unexpired links for the
email (one live link at a time).

**Rate limits (FR-013)**: ≤5 requests per email address per rolling hour AND ≤20
requests per source IP per rolling hour. On exceed, the response is **still 202
with the identical neutral body** (preserves no-enumeration guarantee — the
rate limit cannot itself become an oracle). No `Retry-After` header is returned
(would leak the limit). Exceedance is logged server-side as
`auth.magic_link.rate_limited reason=<email_quota|ip_quota>` without the email
value.

Body `MagicLinkRequest`: `{ "email": "user@example.com", "next": "/" }`

**202** `MagicLinkRequested`: `{ "detail": "If that address can sign in, a link is on its way." }`

Always 202 with identical body whether or not the account exists, whether or not
delivery succeeds, and whether or not the request was rate-limit-dropped (FR-009 +
FR-013; delivery failures are logged server-side without the token). **404** if
method disabled.

## POST /magic-link/verify

Consume a link token. Public.

Body `MagicLinkVerify`: `{ "token": "<64 hex chars>" }`

**200** `UserPublic` + session cookie set (same shape as `/login`): atomic claim
succeeded; get-or-create user by email.

**401** `{"detail": "This sign-in link is expired or has already been used."}` —
claim failed (unknown, expired, or used token; one message for all three).

**404** if method disabled.

(The emailed URL lands on the frontend route `/auth/verify?token=...`, which POSTs the
token here via `lib/api/client.ts` — keeps the secret out of backend access logs'
query strings after the first hop and lets the page show a friendly error + re-request
form.)

## Security invariants (all endpoints)

- No response, timing-distinguishable path, or notice reveals account existence.
- Raw tokens/codes/verifiers never logged; sign-in events logged as
  `auth.login method=<m> outcome=<ok|refused> user_id=<id|null>` (FR-011).
- Session cookie semantics identical to existing `/login` (httpOnly, SameSite=Lax,
  Secure in prod).
