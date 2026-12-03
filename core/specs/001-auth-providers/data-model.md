# Data Model: Multi-Provider Login

**Feature**: 001-auth-providers | **Date**: 2026-06-12

All new tables follow constitution rules: UUID (CHAR(36)) primary keys, timezone-aware
UTC timestamps, auto-updated `updated_at`.

## Modified: `users`

| Change | Detail |
|---|---|
| `hashed_password` | `String(255)` becomes **nullable** — OAuth/magic-link-born accounts have no password |

Invariants:
- A user with `hashed_password IS NULL` cannot use password login (401 "Invalid
  credentials" — same neutral message, no enumeration).
- Email remains unique, normalized lowercase — it is the cross-method identity join.

## New: `external_identities`

| Column | Type | Constraints |
|---|---|---|
| `id` | CHAR(36) | PK, UUID4 |
| `user_id` | CHAR(36) | FK → users.id, ON DELETE CASCADE, indexed |
| `provider` | String(32) | `"google"` \| `"microsoft"`; part of unique pair |
| `subject` | String(255) | provider's stable `sub` claim; part of unique pair |
| `email_at_link` | String(255) | verified email seen at link time (audit/debug; NOT used for lookups) |
| `created_at` | DateTime(tz) | default now |
| `updated_at` | DateTime(tz) | auto-update |

Constraints: `UNIQUE(provider, subject)`. One user MAY have many identities
(Google + Microsoft). Relationship: `User.identities` (selectin, cascade delete-orphan).

State: created once at first provider sign-in; never mutated except `updated_at` /
`email_at_link` refresh on subsequent logins.

## New: `magic_link_tokens`

| Column | Type | Constraints |
|---|---|---|
| `id` | CHAR(36) | PK, UUID4 |
| `email` | String(255) | normalized lowercase, indexed; NOT an FK (account may not exist yet) |
| `token_hash` | String(64) | SHA-256 hex of raw token, unique, indexed |
| `expires_at` | DateTime(tz) | now + 15 minutes |
| `used_at` | DateTime(tz) | nullable — set exactly once on consumption |
| `created_at` | DateTime(tz) | default now |
| `updated_at` | DateTime(tz) | auto-update |

State transitions:

```
issued ──(verify, atomic claim)──► used        [used_at set; terminal]
issued ──(15 min pass)───────────► expired     [terminal; pruned by later sweep]
```

Validation rules (from FR-006, FR-009):
- Raw token: `secrets.token_hex(32)`; only the SHA-256 hash is stored.
- Consumption MUST be atomic: `UPDATE ... SET used_at = now WHERE token_hash = :h AND
  used_at IS NULL AND expires_at > now` — zero rows affected ⇒ refuse with the generic
  "expired or used" message.
- Issuing a new token INVALIDATES all prior unexpired tokens for that email (newest
  link wins — one live link at a time, Slack/Notion pattern). Request rate limiting
  still applies; responses stay neutral regardless.

## Unchanged: `sessions`

All methods call the existing `create_session()`; cookie name, hashing, expiry, and
logout are untouched (FR-008, FR-010).

## Config additions (pydantic-settings, not DB)

| Setting | Default | Purpose |
|---|---|---|
| `AUTH_PASSWORD_ENABLED` | `true` | toggle password method |
| `AUTH_GOOGLE_ENABLED` / `AUTH_GOOGLE_CLIENT_ID` / `AUTH_GOOGLE_CLIENT_SECRET` | `true` / — / — | Google OAuth |
| `AUTH_MICROSOFT_ENABLED` / `AUTH_MICROSOFT_CLIENT_ID` / `AUTH_MICROSOFT_CLIENT_SECRET` | `true` / — / — | Microsoft OAuth |
| `AUTH_MICROSOFT_ACCOUNT_TYPES` | `personal` | `personal` \| `work_school` \| `both` → Entra authority `consumers` \| `organizations` \| `common` + `tid` claim check |
| `AUTH_MAGIC_LINK_ENABLED` | `true` | toggle magic link |
| `MAGIC_LINK_PROVIDER` | `resend` | provider key (`resend`, `console`) |
| `RESEND_API_KEY` / `EMAIL_FROM` | — | Resend credentials + sender |
| `MAGIC_LINK_EXPIRE_MINUTES` | `15` | validity window |

Startup validation: at least one method effectively enabled (enabled flag AND required
credentials present); a method enabled without credentials fails startup loudly in
production, downgrades to disabled-with-warning in dev.
