# Changelog

All notable changes to **sane-core** will be documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). This
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

The substrate→distribution upgrade discipline (per **ADR_S0001**, Accepted
2026-07-03) applies to every release: distributions pin to a specific `sane-core` version
and absorb new versions through the **flag → verify → fix → adopt** procedure.
No distribution ever auto-pulls a sane-core update — including security patches,
which use the same procedure with elevated priority.

---

New entries go in `core/changes/` as fragments (see
[`changes/README.md`](./changes/README.md)); a release writes them in here.

<!-- towncrier release notes start -->

## [1.1.0a5] — 2026-12-06

### Security

- New passwords, at sign-up and when changed, are refused when they are on a bundled list of
  common passwords (422 `password_too_common`): the 39,329 entries of 8 or more characters
  among the 100,000 most common in SecLists' `xato-net-10-million-passwords-100000.txt` (MIT),
  compared without regard to case. `docs/SECURITY.md` now proposes time frames for fixing
  vulnerable dependencies (critical 7 days, high 30, medium 90, low at the next routine
  update). ASVS L1: V6.2.2, V6.2.3, V6.2.4 and V15.1.1 are met, and the profile picture upload
  is assessed under V5. ([#61](https://github.com/tortu-ai/sane/pull/61))

### Added

- **Change your password** on the account page, or with `POST /api/v1/auth/me/password`
  (`current_password` and `new_password`). The current password is required; a wrong one
  is a 403 `wrong_password`, recorded as `user.password.change_fail`. On success every other
  sign-in ends, this one stays, and `user.password.change` is recorded. An account that signs
  in without a password gets a 409 `no_password`. Limited like login, per IP and per user
  (`RATE_LIMIT_PASSWORD_CHANGE`, `10/minute;100/hour`). ([#61](https://github.com/tortu-ai/sane/pull/61))
- **Plugins can give their permissions to Sane's roles:** `AccessRegistry.grant(role, permissions, owner=...)` adds an app's or plugin's own permissions to a role it doesn't own, such as `admin` or `member`. It refuses anyone else's permission. ([#69](https://github.com/tortu-ai/sane/pull/69))

### Fixed

- **ASVS check on an app without passwords:** the default-accounts check (V6.3.2) now passes when the app has password sign-in off, so its sign-in route answers 404 and opens no session. ([#69](https://github.com/tortu-ai/sane/pull/69))


## [1.1.0a4] — 2026-12-05

### Added

- A Sane admin can switch a plugin off and on again at `/admin/plugins`, with
  no redeploy. Off stops the plugin's routes (404 `plugin_off`), background
  tasks and nav at once and keeps its data. Its code stays loaded until the
  server restarts; after a restart the loader doesn't import it at all. The
  switches live in the new `sane.plugin_switches` table (run `db upgrade`), a
  change reaches every process within `PLUGIN_SWITCH_REFRESH_SECONDS`, and
  `ADMIN_RESTART_ENABLED=true` adds a Restart button for installs whose process
  manager restarts the server (Docker's `restart: unless-stopped`). sane-core's
  built-ins, sign-in among them, can't be switched.

  Code can now get an access token for a connected Google account:
  `sane_core.connections.google.google_access_token(db, connection=...)` runs
  the refresh grant with the stored refresh token, caches the access token in
  memory until a minute before it expires, and keeps the connection's health
  up to date (`ok`, `failed` when Google refuses the refresh token and the
  account must be connected again, `degraded` when Google can't be reached).
  The Connections page's Test button now checks a Google connection the same
  way instead of only decrypting it. ([#62](https://github.com/tortu-ai/sane/pull/62))

### Fixed

- A driverless `postgresql://` or `postgres://` `DATABASE_URL` now gets the asyncpg
  driver (`postgresql+asyncpg://`). Before, Sane accepted `postgresql://` but
  `db upgrade` then opened it with psycopg and failed with
  `invalid connection option "server_settings"`, and refused `postgres://`.
  A URL that names its driver is kept as it is. ([#57](https://github.com/tortu-ai/sane/pull/57))


## [1.1.0a3] — 2026-12-04

### Security

- **One HTML sanitizer.** Post bodies (`sane_core.render.SafeHtml` and
  `sane_core.render.sanitize_html`) and user HTML (`sane_core.security.html.sanitize_html`)
  now run the same nh3 sanitizer, `sane_core.security.html.sanitize`, with named profiles
  (`POST_BODY`, `USER_HTML`) defined in one module. Existing imports keep working, and
  user HTML is cleaned exactly as before. Post bodies are cleaned as before except that a
  link or image URL starting with two slashes or backslashes (`//host`, `/\host`,
  `\\host`), which a browser follows to another site although it reads as relative, is
  now dropped. ([#47](https://github.com/tortu-ai/sane/pull/47))
- **ZAP baseline scan in CI.** Pull requests into main that change sane-core's
  code now start the app and run ZAP's passive baseline scan against it. A
  High-risk alert fails the check; the rest is listed in the job summary and the
  `zap-baseline` artifact. Apps built on Sane can call the same workflow,
  `.github/workflows/sec-zap.yml`. See `docs/adr/ADR_S0019_Dynamic_Scan_ZAP_Baseline.md`. ([#50](https://github.com/tortu-ai/sane/pull/50))
- **Security headers on every screen.** The console sends a Content-Security-Policy
  with a fresh nonce on every page (`script-src 'self' 'nonce-…' 'strict-dynamic'`,
  `default-src 'self'`, `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`,
  `frame-ancestors 'none'`), and `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`,
  `Referrer-Policy`, a deny-all `Permissions-Policy`, `Cross-Origin-Opener-Policy: same-origin`,
  `Cross-Origin-Resource-Policy: same-origin` and `Cross-Origin-Embedder-Policy: credentialless`
  on every route, and no longer says `X-Powered-By: Next.js`. Apps get the same from
  `@tortu-ai/sane-ui/security` (`withSaneSecurityHeaders` in next.config, `saneSecurity` in
  middleware.ts) and add their own hosts, such as a map tile server, with `csp.extend`. API
  responses now also carry `Cross-Origin-Resource-Policy: same-site`. Every form in the screens
  posts, so a sign-in form submitted before its script loads no longer puts the email in the URL. ([#52](https://github.com/tortu-ai/sane/pull/52))

### Added

- **Optional profile pictures**: `POST`, `GET` and `DELETE /api/v1/auth/me/picture`,
  and `picture_url` / `picture_small_url` on `/me`. Uploads are decoded with Pillow,
  cropped square and stored as clean 512 and 128 px WebP files in the media store,
  with all photo metadata (EXIF and GPS, XMP, ICC) removed and the original never
  kept. Included in the data export, removed by "delete my data", and removable by a
  Sane admin. HEIC needs the new `heic` extra (`sane-core[heic]`, pillow-heif). The
  console shows the picture, or the user's initials, through the new `Avatar`
  component in `@tortu-ai/sane-ui`, and no longer asks Gravatar for one. Migration
  `25d76222d6fc` adds two nullable columns to `sane.users`. ([#51](https://github.com/tortu-ai/sane/pull/51))
- **ASVS tests.** Tests that check an OWASP ASVS 5.0 Level 1 requirement carry
  `@pytest.mark.asvs("V…")`, and `pytest -m asvs` runs them. The checks over
  HTTP are in `sane_core.testing.asvs`, a pytest plugin an app can run against
  itself (`docs/ASVS_Tests.md`). `docs/ASVS_L1.md` names the tests for each
  requirement and lists the checks a person makes. ([#53](https://github.com/tortu-ai/sane/pull/53))
- **HEIC profile pictures in the Docker image**: the backend image decodes HEIC
  uploads (iPhone photos) to WebP. pillow-heif is built there from its source
  against libheif 1.23.7 and libde265 1.1.3, both built from source with every
  encoder off, so the image has no x265 and no GPL code; `scripts/image-test.sh`
  checks both in CI and lists every library the app loads with its licence.
  Outside the image, `sane-core[heic]` stays opt-in; its floor is now
  `pillow-heif>=1.9.0`. ([#54](https://github.com/tortu-ai/sane/pull/54))

### Changed

- **Admin pages are translated**: the admin home, Users, Members, Audit log and Service keys pages, their tables, dialogs and messages now use the `sane.admin` strings, in English, Spanish and French (Spanish and French are machine translations awaiting review). Their dates follow the language chosen in Sane instead of the browser's. ([#46](https://github.com/tortu-ai/sane/pull/46))


## [1.1.0a2] — 2026-12-03

### Security

- **Docker images pass the release scan again.** Both runtime images now pull
  their base OS's security fixes at build time, the backend image drops the
  base image's unused pip, setuptools and wheel, and the frontend image drops
  npm, which the runtime never runs. ([#43](https://github.com/tortu-ai/sane/pull/43))

### Fixed

- **Admin tables** sort ascending on a header's first click, also when it is clicked before the rows have loaded (it used to sort descending then). ([#43](https://github.com/tortu-ai/sane/pull/43))
- **Migration tracks** connect with `search_path = public`, so a track whose schema has the database user's name (user `bugout`, schema `bugout`) no longer has `alembic check` and autogenerate see all its tables as missing. ([#44](https://github.com/tortu-ai/sane/pull/44))


## [1.1.0a1] — 2026-12-03

### BREAKING

- An app error raised with a plain English message and no `key=` now shows the generic text for its slug (for example "Not found.") to users whose language is Spanish or French; English users still see the message. Give such errors a key in the app's own string files to translate them. ([#21](https://github.com/tortu-ai/sane/pull/21))
- **Sane runs only on Postgres, in development and tests too.** Sane refuses to
  start when `DATABASE_URL` is a SQLite URL (or anything but
  `postgresql+asyncpg://...`), in every `ENV`. The default `DATABASE_URL` is
  now `postgresql+asyncpg://localhost:5432/sane`, and the `aiosqlite` driver is
  no longer installed. Apps on Sane need a Postgres database wherever they run:
  the dev `docker-compose.yml` now starts a `postgres:16` container (set
  `POSTGRES_PASSWORD` in `.env`), and an app's test suite needs a Postgres
  server too. SQLite dev data (the old `sane_dev_db` volume) is not carried over. ([#23](https://github.com/tortu-ai/sane/pull/23))
- **Sane's tables move into a `sane` Postgres schema, and each app's tables
  belong in a schema of their own.** The migration `68c07f783a8b` moves every
  Sane table (rows, indexes and keys included) from `public` to `sane`, and
  Sane's Alembic version table now lives at `sane.alembic_version`; an
  install that kept it in `public` has it moved on the next `alembic upgrade
  head`. Apps must: run Sane's track (`alembic upgrade head` in sane-core's
  backend) before their own; put their tables in a schema named after the app
  on a metadata from `sane_core.migrations.schema_metadata("<app>")`, with
  no name prefix, and move existing prefixed tables there with a migration of
  their own; make their `alembic/env.py` call
  `sane_core.migrations.run_track(schema="<app>", target_metadata=...)`, so
  their version table sits in their schema; point foreign keys at Sane's
  column objects (`ForeignKey(User.id)`), not `"users.id"` strings; and
  qualify any raw SQL against Sane's tables (`sane.users`). Index names from
  the naming convention are now `ix_<table>_<column>`. Sane also refuses to
  start when the installed sane-core doesn't match the app's
  `[tool.sane].sane_core_version`. ([#31](https://github.com/tortu-ai/sane/pull/31))
- **Admins need two-step sign-in.** A Sane super admin, or a group admin using
  an admin permission, gets 403 `two_step_setup_required` from admin-only
  routes until they turn two-step on (the screens send them to Account).
  That covers the admin pages and translation overrides (`SaneAdmin`), and
  `audit.view` and `service_keys.manage` are admin-only too. A demo site's
  shared demo accounts are exempt and can't turn two-step on.
  `TWO_STEP_REQUIRED_FOR_ADMINS=false` turns this off with `ENV=test` or
  `development` only; production refuses to start with it. Apps can mark their
  own permissions admin-only with `add_permission(..., admin=True)`. Login and
  magic-link verify may now answer `{"two_step_required": true}` instead of the
  user. ([#38](https://github.com/tortu-ai/sane/pull/38))

### Security

- **Production refuses http origins.** Besides wildcards, `ALLOWED_ORIGINS`
  in production may only hold https origins (http is allowed for localhost). ([#7](https://github.com/tortu-ai/sane/pull/7))
- **CSRF origin check.** A POST, PUT, PATCH or DELETE whose `Origin` (or
  `Referer`) is not one of `ALLOWED_ORIGINS` or the backend's own origin is
  refused with 403 `csrf_failed`. Requests with neither header pass. ([#7](https://github.com/tortu-ai/sane/pull/7))
- **Link checker for user-typed links** (`sane_core.net.validate_link`, and
  `SafeLink` as a request-model field type): http(s) only, a host, no user
  name or password, no spaces, at most 2048 characters.
  `check_outbound_url` runs the same checks first. ([#7](https://github.com/tortu-ai/sane/pull/7))
- **Security headers via `secure`.** Besides the CSP, X-Content-Type-Options
  and X-Frame-Options, every response now carries Referrer-Policy,
  Cross-Origin-Opener-Policy, Permissions-Policy and
  X-Permitted-Cross-Domain-Policies, plus HSTS in production. The middleware
  is now pure ASGI and wraps every other middleware. ([#7](https://github.com/tortu-ai/sane/pull/7))
- **Rate limits on sign-in** (`sane_core.security.ratelimit`, slowapi). One
  limiter keyed by client IP limits login, register, and magic-link request
  and verify (`RATE_LIMIT_LOGIN`, `RATE_LIMIT_REGISTER`,
  `RATE_LIMIT_MAGIC_LINK_REQUEST`, `RATE_LIMIT_MAGIC_LINK_VERIFY`; turn all off
  with `RATE_LIMIT_ENABLED=false`). Over a limit the API answers 429
  `rate_limited` in the error envelope with `Retry-After`. Counters are in
  memory per worker unless `RATE_LIMIT_STORAGE_URI` names a shared store
  (`redis://...`). Any route can opt in with
  `dependencies=[Depends(rate_limit("scope", "20/hour"))]`. The silent
  magic-link per-email and per-IP windows are unchanged. ([#7](https://github.com/tortu-ai/sane/pull/7))
- **`TRUSTED_PROXIES`** names the reverse proxies whose X-Forwarded-For is
  believed when finding the client IP (rate limits, magic-link windows, the IP
  stored on sessions). Empty by default, so forwarded headers are ignored.
  The bundled nginx now sets X-Forwarded-For to the peer address instead of
  appending to the client's own header: uvicorn trusted the left-most hop,
  so a client could pick its own IP. ([#7](https://github.com/tortu-ai/sane/pull/7))
- **OAuth redirect URIs come from configuration, not the Host header.** The
  callback URI sent to Google or Microsoft was built from the request, so a
  forged Host header could change it. It is now `APP_BASE_URL` (or the first
  `ALLOWED_ORIGINS` entry) plus the route path, the same at authorize and at
  the code exchange; the copy in the state cookie is no longer read. ([#8](https://github.com/tortu-ai/sane/pull/8))
- **Settings errors no longer echo the bad value**, so a malformed key in the
  environment is never printed at startup (`hide_input_in_errors`). ([#9](https://github.com/tortu-ai/sane/pull/9))
- Google sign-in for a deleted account now lands on the login page with a notice. New rate limits: `RATE_LIMIT_OAUTH` for the OAuth start and callback, `RATE_LIMIT_GROUPS_INVITE` for sending invites. Dev tools sign-in records the client IP through `TRUSTED_PROXIES`. ([#16](https://github.com/tortu-ai/sane/pull/16))
- **Sign-up gate** (`sane_core.auth.signup`): `SIGNUP_MODE` = `open` (default,
  unchanged behaviour) | `allowlist` | `invite_only`, with
  `SIGNUP_ALLOWED_EMAILS` / `SIGNUP_ALLOWED_DOMAINS`, decides who may get an
  account. It runs wherever an account is created: password register, magic
  link, Google and Microsoft. The allowlist admits only a proved email (a
  password sign-up or a Microsoft work/school email without `xms_edov` can't
  match it); an open invite admits its email, and a password sign-up proves it
  with the new `invite_token` field on `POST /api/v1/auth/register`. Every
  refusal is `signup_not_allowed` (403), checked before the taken-email check,
  so it reveals nothing about the list or existing accounts; a refused OAuth
  sign-up lands on `/login?notice=signup_closed`. Existing accounts keep
  signing in. ([#19](https://github.com/tortu-ai/sane/pull/19))
- Storybook's docgen plugin now uses glob 14 and minimatch 11, clearing three moderate Dependabot alerts in frontend build tools. ([#20](https://github.com/tortu-ai/sane/pull/20))
- The data export never holds password hashes, session or sign-in tokens, connection credentials or API key hashes, and drops any other field whose name looks like a secret. "Delete my data" deletes the user's stored connection credentials and ends every session; both actions are rate-limited (`RATE_LIMIT_ACCOUNT_EXPORT`, `RATE_LIMIT_ACCOUNT_DELETE`) and recorded in the audit log. ([#22](https://github.com/tortu-ai/sane/pull/22))
- Sane refuses to start (outside `ENV=test`) when no sign-in method works, such as passwords off with the oauth-connect plugin disabled. The CSRF origin check exempts POSTs to the OAuth sign-in callback only, for providers that answer with `form_post`. A deleted account following a magic link lands on `/login?notice=account_deleted`. New rate limit `RATE_LIMIT_OAUTH_CONNECT` covers connecting an outside account. ([#26](https://github.com/tortu-ai/sane/pull/26))
- **XSS gate.** ESLint now fails the frontend build on `dangerouslySetInnerHTML`,
  `innerHTML`/`outerHTML` assignment, `insertAdjacentHTML`, `document.write` and
  `javascript:` URLs, outside the one `SafeHtml` component. Semgrep rules in
  `.semgrep/xss.yml` cover the same, plus Python `HTMLResponse` built from
  formatted strings, Jinja2 `autoescape=False` and `Markup()` on non-literals. ([#29](https://github.com/tortu-ai/sane/pull/29))
- **Security scanning on every pull request:** `sec-continuous.yml` runs
  gitleaks over the new commits, Semgrep with the community rules at a pinned
  commit plus the repo's own `.semgrep/` XSS rules, pip-audit over the whole uv workspace and `pnpm audit`;
  `core-security.yml` now calls it on every PR and push, not only weekly.
  `sec-release.yml` adds a Trivy scan of the backend and frontend images
  (failing on HIGH or CRITICAL with a fix), and `core-release.yml` runs it
  before building a release. Apps built on Sane can call both. No account,
  token or secret is needed. `.gitleaks.toml` allows the made-up values in test code, so a
  full-history scan passes. ([#30](https://github.com/tortu-ai/sane/pull/30))
- `PUT /api/v1/groups/active` no longer tells a caller whether a group id exists: it used to answer `group_not_found` for an unknown id and `not_a_member` for someone else's group, so a signed-in user could test ids. Both now get `not_a_member` (404); no group's rows, names or members were exposed. Only a Sane super admin is still told `group_not_found`. ([#32](https://github.com/tortu-ai/sane/pull/32))
- Behind the tenancy firewall, a signed-in request that names a group other than the one its session works in (`X-Sane-Group`) is now refused with `group_forbidden` (403) instead of the header being ignored. The group still comes only from the session. ([#32](https://github.com/tortu-ai/sane/pull/32))
- **No sign-in method skips the second step:** for a user with two-step on,
  password, magic link, Google and Microsoft each leave a pending session that
  signs nobody in until a code is accepted. Codes are refused once their time
  step was used, attempts are rate limited per IP (`RATE_LIMIT_TWO_STEP`) and
  per user, and turning on, turning off, new recovery codes, using one and a
  failed second step are audited. ([#38](https://github.com/tortu-ai/sane/pull/38))

### Added

- **Data-model write-up** (`docs/DATA_MODEL.md`) with the table rules: UUID
  ids, time-zone-aware timestamps, JSONB on Postgres (the new
  `sane_core.database.JSONDocument` type), app-prefixed table names. ([#5](https://github.com/tortu-ai/sane/pull/5))
- **User profile fields and soft delete** (`sane_core.users`). Users have a
  `display_name` and a `preferred_language` (a BCP-47 tag whose language Sane
  ships: `en`, `es` or `fr`; stored in canonical case, anything else is a
  422). Both show in `GET /api/v1/auth/me` and change through the new
  `PATCH /api/v1/auth/me`. `soft_delete_user` sets `users.deleted_at`, ends
  the user's sessions and revokes open invites to their email; the row and
  everything pointing at it are kept. A deleted user can't sign in by any
  method (`AccountDeletedError`, `account_deleted`, 403; password login
  answers its usual 401) and can't be invited. ([#5](https://github.com/tortu-ai/sane/pull/5))
- **`oauth-connect` plugin** (`sane_core.plugins.builtin.oauth_connect`). Google,
  Microsoft and magic-link sign-in moved out of `sane_core.auth` into a
  built-in plugin that is on by default (built-ins load without a pin; every
  app needs sign-in). `SANE_PLUGINS_DISABLED=oauth-connect` leaves password
  sign-in only, and `GET /api/v1/auth/providers` then lists password alone.
  URLs, cookies, notices, account linking and rate limits are unchanged. ([#8](https://github.com/tortu-ai/sane/pull/8))
- **`APP_BASE_URL`** setting: the public origin OAuth redirect URIs are built
  on. Empty means the first `ALLOWED_ORIGINS` entry. ([#8](https://github.com/tortu-ai/sane/pull/8))
- **Connection key rotation.** Each connection records the key version that
  encrypted it (`connections.key_version`). `CONNECTIONS_MASTER_KEY` stays
  valid as version 1; `CONNECTIONS_KEYS` adds more (`2:<key>,3:<key>`) and the
  highest encrypts new secrets. `python -m sane_core.cli connections
  rotate-keys` re-encrypts older secrets with the newest key. Sane still
  refuses to start without a key. ([#9](https://github.com/tortu-ai/sane/pull/9))
- **Connections owned by a user, a group or the app** (`connections.owner_kind`
  + `owner_id`). Existing connections become user-owned. Service functions
  take `owner=` as a `User` or a `ConnectionOwner` (`.user`, `.group`,
  `.app`); signatures that took a `User` still work. ([#9](https://github.com/tortu-ai/sane/pull/9))
- **Connecting outside accounts** (oauth-connect plugin). A signed-in user
  connects a Google account through `GET /api/v1/auth/connect/google/start`;
  the callback stores its refresh token in the Connections store (type
  `google-oauth`, encrypted) and returns to an app path with `connected=` or
  `connect_error=`. Same state, PKCE and config-built redirect URI as
  sign-in, and the flow is bound to the user who started it.
  `GET /api/v1/auth/connect/providers` lists what this install can connect.
  Settings: `OAUTH_CONNECT_GOOGLE_ENABLED`, `OAUTH_CONNECT_GOOGLE_CLIENT_ID` /
  `_SECRET` (falling back to the Google sign-in client) and
  `OAUTH_CONNECT_GOOGLE_SCOPES`. ([#10](https://github.com/tortu-ai/sane/pull/10))
- **Service keys** (`sane_core.service_keys`, table `service_keys`): API keys
  for Helm, app-to-app calls and devices. A key (`sane_<prefix>_<secret>`) is
  shown once; only its SHA-256 hash and a 12-character prefix are stored. A
  key is owned by the app (any group) or by one group, carries registered
  permissions, and can expire and be revoked. `require_service_permission`
  authenticates `Authorization: Bearer` and checks the permission (401
  `service_key_invalid`, 403 without the permission or outside its group). ([#11](https://github.com/tortu-ai/sane/pull/11))
- **Structured logs, request ids and error tracking** (`sane_core.observability`).
  Every log line goes through structlog: JSON lines in production, readable
  lines in development (`LOG_FORMAT`, `LOG_LEVEL`), each with the request id.
  Every request gets an `X-Request-ID` (asgi-correlation-id; a valid incoming
  one is kept), returned on the response, exposed to the browser through
  CORS, and used as the error envelope's `trace_id`. One access line per
  request (`http.request`: method, route template, status, duration; no query
  strings, cookies or tokens) replaces uvicorn's, and lets Helm count each
  app's traffic. sentry-sdk sends errors to GlitchTip only when `SENTRY_DSN`
  is set, with `send_default_pii` off. ([#12](https://github.com/tortu-ai/sane/pull/12))
- **Audit log** (`sane_core.audit`, table `audit_events`): an append-only
  record of who did what, acting as whom, in which group, to what, when, with
  the request id when one is set and small secret-free details.
  `record_audit(...)` writes a row (secret-looking detail keys are dropped);
  the ORM refuses to change or delete one. Profile updates, user deletion,
  connection create/update/delete, key rotation and service key issue and
  revoke are recorded. `soft_delete_user`, the connection functions and
  `revoke_service_key` take an optional `actor` / `revoked_by`. ([#13](https://github.com/tortu-ai/sane/pull/13))
- **Join requests**: `POST /api/v1/groups/join-requests` with a group's
  handle asks to join (a `pending` membership); people with `members.manage`
  list them at `GET /api/v1/groups/{id}/join-requests` and approve (optionally
  with a role; only an admin can grant admin) or decline them. Requests,
  approvals and declines are written to the audit log
  (`membership.request`, `membership.approve`, `membership.decline`). ([#19](https://github.com/tortu-ai/sane/pull/19))
- **Group switcher** in the console sidebar: a labelled select of the
  signed-in user's groups that switches the session's active group with
  `PUT /api/v1/groups/active` (`lib/api/groups.ts`,
  `components/shell/Group_Switcher.tsx`). ([#19](https://github.com/tortu-ai/sane/pull/19))
- **Language choice**: users pick their language on the account page (stored in `preferred_language`, set through `PATCH /api/v1/auth/me`); without a choice Sane follows the browser's `Accept-Language`, then English. New `require_sane_admin` dependency (`SaneAdmin`) for instance-wide admin routes. ([#21](https://github.com/tortu-ai/sane/pull/21))
- **Translation overrides**: a `translation_overrides` table and an admin-only API at `/api/v1/i18n/overrides` to list, set and delete wording that wins over the string files, without a release. Changes are audited (`translation_override.set` / `.delete`) and reach every worker within `I18N_OVERRIDES_REFRESH_SECONDS` (default 60). The public `GET /api/v1/i18n/messages` gives the screens role and permission names and the overrides. ([#21](https://github.com/tortu-ai/sane/pull/21))
- **Translations**: Sane's strings live in per-language files, English as the base, with Spanish and French shipped as machine translations to be checked. The backend uses Babel `.po` files (`sane_core.i18n`, with `translate()` and `add_catalog()` for an app's own strings); the screens use next-intl, set `<html lang>` and show dates and numbers the local way. The login, check-email, sign-in link, account and settings screens are translated. See `docs/TRANSLATIONS.md`. ([#21](https://github.com/tortu-ai/sane/pull/21))
- **Export my data and delete my data.** Signed-in users can download everything Sane and the app keep about them as JSON (`GET /api/v1/auth/me/export`, "Export my data" on the account page) and delete it with their account (`POST /api/v1/auth/me/delete`, confirmed by typing their email). Apps and plugins register the tables that hold a user's rows with `register_user_table` or `register_user_data` (`sane_core.users`) so both cover them, and `SoftDeleteMixin` plus `scope_to_tenant`, which now leaves soft-deleted rows out, give every table the same soft-delete rule. ([#22](https://github.com/tortu-ai/sane/pull/22))
- **Email sending** for apps: `sane_core.email.send_email` renders a per-language template (`en`, `es`, `fr`, falling back to English, picked from the recipient's `preferred_language`) and sends it through the app's or a group's new `smtp` or `resend` connection, recording the connection's last use and health. `EMAIL_BACKEND=console` logs messages instead, for development and tests; `APP_ID` names the app's own connections. ([#24](https://github.com/tortu-ai/sane/pull/24))
- **Costs plugin** (`plugins/costs`, `sane-plugin-costs` 0.1.0, opt-in): an app
  declares its fixed costs under `[[tool.sane.costs.fixed]]` in its
  `pyproject.toml`, checked at startup, and `GET /api/v1/plugins/costs` serves
  them with a monthly total per currency to app-owned service keys that carry
  the new `costs.read` permission. No table, no browser access. ([#25](https://github.com/tortu-ai/sane/pull/25))
- **Shared CI for apps built on Sane:** reusable workflows `ci-backend.yml`
  (uv, ruff, pytest with coverage gates, optional PostgreSQL),
  `ci-frontend.yml` (pnpm lint, typecheck, unit tests, build) and
  `ci-licenses.yml` (fails on GPL or AGPL dependencies, LGPL allowed), which
  `core.yml` now calls too. `scripts/licenses.py` runs the same licence check
  locally and writes `THIRD_PARTY_NOTICES`; `pip-licenses` (MIT) is a new dev
  dependency. ([#27](https://github.com/tortu-ai/sane/pull/27))
- **Background jobs and a scheduler** (`sane_core.jobs`, on procrastinate with
  psycopg 3): core, apps (`register_jobs`, `JOBS_MODULES`) and plugins
  (`BasePlugin.job_blueprint()`) register tasks and cron periodic tasks; a new
  migration creates procrastinate's tables in their own `procrastinate` schema;
  `python -m sane_core.cli jobs worker` runs them, as the `worker` service in
  both compose files. The maps plugin can refresh its feeds on a timer
  (`MAPS_FEED_REFRESH_CRON`, off by default). See `docs/JOBS.md`. ([#28](https://github.com/tortu-ai/sane/pull/28))
- **User HTML:** `sane_core.security.html.sanitize_html` (nh3, strict allowlist:
  basic formatting and http/https/mailto links with `rel="noopener noreferrer
  nofollow"`, images only on request and only over https) and the `SafeHtml`
  component, which renders only a `SanitizedHtml` value the backend sanitized.
  See `core/docs/SECURITY.md`, "User HTML". ([#29](https://github.com/tortu-ai/sane/pull/29))
- **Alembic tracks for apps and plugins** in `sane_core.migrations`:
  `schema_metadata(schema)` gives an app or plugin a metadata in its own
  schema, and `run_track(schema=..., target_metadata=...)` runs its
  `alembic/env.py` as its own track, with its version table in that schema
  and autogenerate and `alembic check` kept to it. **Version check at
  startup:** `create_sane_app` reads the app's `[tool.sane].sane_core_version`
  (an exact release, or a specifier such as `">=1.0,<2"`) and stops with a
  `SaneVersionError` naming both versions when the installed sane-core
  doesn't match. See `docs/DATA_MODEL.md`, "Schemas and migration tracks". ([#31](https://github.com/tortu-ai/sane/pull/31))
- **Tenant isolation CI job**: `core.yml` runs the tests marked `isolation` as a job of its own ("Tenant isolation", reusable as `.github/workflows/tenant-isolation.yml`). The new suite in `tests/isolation/` finds every group-scoped route from the app and checks that people outside a group (and spoofed group, user and forwarded-for headers) can't read, change or delete its rows, with tenancy off and on. ([#32](https://github.com/tortu-ai/sane/pull/32))
- **Backups with restic**: an opt-in `backup` service in the production stack
  (`COMPOSE_PROFILES=backup`) dumps the database and backs it up with the
  uploaded files once a day into a restic repository, prunes old snapshots, and
  reports unhealthy when backups stop. `restore` brings a snapshot back into a
  scratch database and directory and checks row counts and file checksums; CI
  runs it on every change. Uploads now live on a `sane_media` volume. See
  `docs/BACKUPS.md`. ([#33](https://github.com/tortu-ai/sane/pull/33))
- **Accessibility gate**: `pnpm test:a11y` runs axe-core with the WCAG 2.1 A and AA rules on the sign-in, verify, home, account and settings screens in light and dark, and CI's new Accessibility job fails on any violation. See `docs/ACCESSIBILITY.md`. ([#34](https://github.com/tortu-ai/sane/pull/34))
- **Run Sane's migrations from the installed package:** `python -m sane_core.cli db upgrade`
  brings Sane's track to head, then the app's own track (its `alembic.ini`,
  given with `--app-config` or found in the current folder).
  `sane_core.migrations.upgrade_database(app_config)` does the same from a
  deploy script, and `sane_config()` is an Alembic config for Sane's track
  alone. See `docs/DATA_MODEL.md`, "Schemas and migration tracks". ([#35](https://github.com/tortu-ai/sane/pull/35))
- **Demo mode** (`sane_core.demo`, `DEMO`, off by default): a demo site runs the
  app's own code with fake data that resets itself. With `DEMO` on, every page
  shows a "Demo: data resets every N hours" banner (`demo` on
  `GET /api/v1/auth/providers`), the login page offers a one-click "Try the demo"
  sign-in (`POST /api/v1/auth/demo`, not mounted otherwise), and the job worker
  wipes and reseeds only the demo data on `DEMO_RESET_CRON` (default every 6
  hours); with `ENV=production` the reset also needs
  `DEMO_ALLOW_PRODUCTION_RESET`. The seed makes `@example.com` demo users, a demo
  group and sample posts with polyfactory and a fixed seed; apps add rows with
  `register_demo_seeder` and plugins with `BasePlugin.demo_seeder()`. New
  `demo_marks` table; `python -m sane_core.cli demo seed|reset`. See
  `docs/DEMO.md`. ([#36](https://github.com/tortu-ai/sane/pull/36))
- **`@tortu-ai/sane-ui`** (`core/ui`, version 0.1.0, not published yet): the
  package an app installs to look like Sane. It holds the theme tokens (light,
  dark, the AA-fixed colors and the brand theme catalog), the shadcn-style
  primitives, `ThemeProvider` / `ThemeToggle`, the shell frame (`ShellFrame`,
  `DomainRibbon`, `DetailDrawer`) and an opt-in PWA shell on Serwist
  (`withSanePwa`, `saneManifest`, `installSaneServiceWorker`) that caches build
  assets only and never an `/api` response, a page or anything sent with
  credentials. The console now imports all of these from the package; its
  screens are unchanged. ([#37](https://github.com/tortu-ai/sane/pull/37))
- **Two-step sign-in with an authenticator app** under `/api/v1/auth/two-step`:
  turn it on (a setup key and an `otpauth://` link), confirm with a first code,
  get ten single-use recovery codes shown once, make new ones, turn it off, and
  the second step of sign-in (`/two-step/verify`). The Account page has a
  Two-step section and sign-in has a code step with a recovery-code option.
  New tables `totp_authenticators` and `two_step_recovery_codes` and the column
  `sessions.two_step_pending` (migration `7b1e2c3d4f50`). New dependency: pyotp
  (MIT). ([#38](https://github.com/tortu-ai/sane/pull/38))
- **Admin pages** at `/admin`: users (Sane admins), group members, invites and
  join requests, the audit log and service keys, with sortable, paged tables on
  TanStack Table, confirm dialogs, a key shown once on issue and a print view
  for the users, members and audit lists. New routes under `/api/v1/admin` and
  `/api/v1/groups/{id}/audit|service-keys` back them, guarded by the new
  `audit.view` and `service_keys.manage` group permissions. ([#39](https://github.com/tortu-ai/sane/pull/39))
- **OWASP ASVS 5.0 Level 1 checklist** in `docs/ASVS_L1.md`: all 70 Level 1
  requirements with a status, the code and tests that show it, and a list of
  the gaps still open. ([#40](https://github.com/tortu-ai/sane/pull/40))

### Changed

- **OAuth sign-in runs on Authlib.** The state and PKCE verifier come from
  Authlib, the authorization URL from its grant-URI builder, the code
  exchange from its `AsyncOAuth2Client`, and ID-token claims are checked by
  its `CodeIDToken`, replacing the hand-written httpx code. ([#8](https://github.com/tortu-ai/sane/pull/8))
- New rows get UUIDv7 ids, which sort by creation time and stay unguessable. Existing ids are unchanged. ([#18](https://github.com/tortu-ai/sane/pull/18))
- Error responses are translated: the envelope keeps its machine `error` slug, and `message` and `hint` come in the request's language, named in a new `Content-Language` header. `SaneError` and its subclasses take `key=` and `params=` to name a string; English messages are unchanged. `sane_core.users.languages` moved to `sane_core.i18n.languages` (the old module still re-exports it). Screens render per request now, since the root layout reads the language cookie and header. ([#21](https://github.com/tortu-ai/sane/pull/21))
- **The backend tests run on Postgres.** The suite builds the schema once into a
  template database and gives each test its own database cloned from it, so no
  state is shared between tests. It reads the server from `TEST_DATABASE_URL`
  (default `postgres:postgres@localhost:5432/sane_test`); CI runs it against a
  `postgres:16` service container. The migration tests run on Postgres too. ([#23](https://github.com/tortu-ai/sane/pull/23))
- **Sane's migrations moved into the package**, from `core/backend/alembic/` to
  `core/backend/sane_core/alembic/`, so the wheel ships them and an app that
  installs sane-core from a tag can run Sane's track. Revision ids and files are
  unchanged; `alembic upgrade head` in `core/backend` still works, and new
  migrations go in `sane_core/alembic/versions/`. ([#35](https://github.com/tortu-ai/sane/pull/35))
- The JavaScript side of `core/` is one pnpm workspace (`frontend/` and `ui/`)
  with its lockfile at `core/pnpm-lock.yaml`. The frontend image builds the
  workspace and its standalone server now starts as `node frontend/server.js`. ([#37](https://github.com/tortu-ai/sane/pull/37))

### Fixed

- A demo site (`DEMO=true`) with passwords off and no Google, Microsoft or magic link now starts: its one-click demo sign-in counts as a sign-in method in both the settings check and the startup check. ([#26](https://github.com/tortu-ai/sane/pull/26))
- Accessibility fixes in the shell and core screens: AA contrast for muted text in light mode and for module and domain names, a label for the domain picker and the account email, names for the developer-tools switch and the footer's settings link, page headings and landmarks, pressed and expanded states on toggles, and the closed detail drawer kept out of the tab order. ([#34](https://github.com/tortu-ai/sane/pull/34))


## [1.1.0a1] — 2026-12-03, entries written before changelog fragments

### Added

- **Maps plugin** (`plugins/maps`, package `sane-plugin-maps` 0.1.0, opt-in:
  fills no socket). Apps register layers (GeoJSON URL, ArcGIS
  FeatureServer/MapServer layer with paging, or inline features) with style
  hints and legend entries. Feeds are fetched through the outbound URL guard
  with a timeout, no redirects and a size cap, and cached so each is fetched
  at most once per interval behind one `refresh(layer)` coroutine. Read-only
  routes under `/api/v1/plugins/maps` serve layers, the legend, cached
  GeoJSON, and point-in-zone and route checks (shapely). New workspace member
  and CI workflow (`plugin-maps.yml`); the backend image copies its manifest.
- **`<MapView>`** (`components/maps/`), a MapLibre GL map with OpenStreetMap
  raster tiles and the "© OpenStreetMap contributors" credit, a configurable
  tile URL (`NEXT_PUBLIC_MAPS_TILE_URL`), layer toggles and a legend, plus the
  maps API client (`lib/api/maps.ts`). New dependency: `maplibre-gl`
  (BSD-3-Clause). The unit test project now compiles JSX so tests can render
  components to static markup.
- **Groups API** at `/api/v1/groups` (`sane_core.tenancy.router`): create a
  group, list my groups, choose the session's active group, rename a group,
  list members, change a member's role, remove a member or leave, and invite
  by email (list, send, revoke, accept). Each route needs a signed-in user and
  checks a Sane permission in the group named in the path; a non-member gets
  `group_not_found`. Errors use the shared envelope. Only an admin can make
  someone an admin. Invites are emailed through the configured sender when
  there is one, and the accept link (`<frontend>/groups/accept?token=...`) is
  returned once to the inviter either way. `GROUP_CREATION=sane_admin` limits
  group creation to Sane super admins (default `anyone`). With tenancy on, add
  `/api/v1/groups` to `TENANCY_EXEMPT_PREFIXES`.
- Email providers gain `send_message(to, subject, text, html)`, so features
  other than magic links can send through the one configured sender;
  `Settings.email_configured` says whether one is set up.
- **Groups, memberships, roles and invites** (`sane_core.tenancy`). A group is a
  `tenants` row. People join through a `memberships` row (one per person per
  group, status `pending`, `approved` or `removed`) that carries their role.
  `create_group` makes the creator its admin; a group always keeps at least
  one admin. Invites store only a SHA-256 hash of the token, expire after 7
  days, are used once, and can only be accepted by a signed-in user whose
  email matches the invite. A newer invite to the same address revokes the
  older one.
- **Roles and permission checks** (`sane_core.access`). Sane's roles are
  `admin`, `member` and `viewer` for every group, over Sane's permissions
  (`group.view`, `group.edit`, `members.view`, `members.invite`,
  `members.manage`). Apps register their own, prefixed with their id
  (`bugout.responder`); a duplicate or clashing name is refused with an error
  that names its owner. `check_permission` and the `require_permission`
  dependency answer yes for a Sane super admin and otherwise ask the install's
  checker: `TableChecker` (membership + role, plus per-group overrides where
  the app turns them on) or `CasbinChecker`, a hook for a pycasbin enforcer
  (Sane doesn't depend on casbin).
- **Active group on sessions** (`sessions.active_tenant_id`). The default
  session principal source uses it when the user is still an approved member,
  else the user's only group. With no group, scoped routes answer
  `group_required` (403); exempt routes still work.

### Changed (breaking)

- **`tenant_id` is a real foreign key to `tenants.id`** on `personas` and on
  every table using `TenantScopedMixin` (it was a plain slug string). Deleting
  a group that still owns rows is refused. The migration moves existing
  persona slugs to tenant ids, creating a tenant for any slug without one.
  Apps with their own scoped tables need the same step in their own
  migration.
- **The session principal source no longer treats each user as their own
  tenant.** The group comes from `default_tenant` (now a group id), else
  membership.

### Security

- **Passwords are hashed with Argon2id** through pwdlib, replacing passlib
  (unmaintained, pinned to bcrypt < 5). Existing bcrypt hashes still verify
  and are rehashed to Argon2id the next time that user logs in.
- **`CONNECTIONS_MASTER_KEY` is required.** Sane refuses to start unless it is
  a valid Fernet key (it may be empty only with `ENV=test`); before, a missing
  key only failed when a stored credential was first used. `sane init`
  generates one. Upgrading: set the key before restarting on this version.

### Changed

- **CI runs again.** The workflows moved from `core/.github/workflows/`, where
  GitHub never ran them, to the repo root as `core.yml`, `core-security.yml`,
  `core-release.yml` (now on `core/v*` tags) and `core-deploy.yml` (manual only
  until its droplet steps are checked against the monorepo).

### Next up

- **Extraction Waves 2–3 (Track C)** — spec 004: `sane_core/registry/` →
  `core/app-registry`, `sane_core/themes/` → `core/theming`; spec 005: design-agent /
  content / workspace split

---

## [1.0.0] — 2026-07-12

First stable release — the "sane v1.0 closeout" gate (Doug bless 260712), cut
jointly with sane-base v1.0.0. From here the ADR_S0001 semver rules tighten:
BREAKING changes require a MAJOR release. The road to 1.0 since the substrate
MVP (0.4.0): plugin host + socket registry (spec 002, shipped 0.4.0), blog
fulfiller extraction (spec 003, 0.5.0), the `app` → `sane_core` package rename
(sane-dev/6, 0.6.0), and the items below.

### Added

- **`core/page-view` socket (spec 006, ADR_S0016)** — server-driven page
  delivery so out-of-tree plugins ship pages without React: new `ROUTED`
  socket cardinality + route table (longest-match resolution, collision
  detection, reserved prefixes), `PageSchema` with 13 block types + wire
  models, `GET /api/v1/plugins/{id}/page` inside the shared plugin error
  boundary, and the frontend `<SchemaRenderer>` + catch-all route with link
  classification (no rehype-raw). First fulfiller: `sane-plugin-showroom`.

### Changed

- **Auth providers (spec 001) verified complete** — 100% coverage on
  `sane_core/auth/*`, live smoke of provider flows, 302s, and the
  magic-link roundtrip incl. single-use guarantee; tasks T001–T031
  evidenced (T032 HITL remains open as an operational follow-up).
- **Next.js pinned to 15.5.20** (sane-dev/7, down from 16): root-layout
  ThemeProvider client-boundary fix (all 26 routes prerender green,
  plugins catch-all included), `proxy.ts` → `middleware.ts` per the 15.x
  convention, hooks-lint v5 reconcile.
- Version now declared 1.0.0 across the tree: backend
  `pyproject.toml` / `sane_core.__version__` (from 0.6.0) and frontend
  `package.json` (from a stale 0.4.0).

---

## [0.6.0] — 2026-07-11

Internal Python package rename: the backend package `app` becomes **`sane_core`**
(sane-dev/6 — strategy=rename, timing=now). This frees the `app` name for
scaffolded distributions (a Sane-based app owns its own `app` package and could
never import the substrate while sane-core also shipped one). The GitHub repo and
PyPI distribution names are unchanged — still **`sane-core`** (dashes kept); only
the importable Python package moved. No schema changes, no migrations, no
behavioral changes. Pre-1.0, BREAKING import-surface changes are permitted in
MINOR releases per ADR_S0001.

### BREAKING

- **Backend package `app` → `sane_core`** — every import moves:
  `from app.<x>` → `from sane_core.<x>`; the entry point / server launch string
  `app.main:app` → `sane_core.main:app`; the `sane.plugins` built-in entry point
  now resolves `sane_core.plugins.builtin.design_agent:DesignAgentPlugin`. Packaging
  (`packages = ["sane_core"]`), coverage source, alembic model imports, Docker
  commands + reload mounts (`/app/sane_core`), and dev/test scripts (`--cov=sane_core`)
  all follow. The socket contracts and the `sane.plugins` entry-point group name are
  unchanged — plugin discovery still resolves.
- **Migration hint for consumers** — any code importing the substrate must
  rewrite `from app.` → `from sane_core.` (sed: `s/\bfrom app\./from sane_core./g`
  and `s/"app\./"sane_core./g`), then pin `sane_core_version = "0.6.0"`. The bundled
  fulfillers `sane-plugin-publish` / `sane-plugin-aggregate` are already updated.

---

## [0.5.0] — 2026-07-04

Extraction Wave 1 (spec 003): the blog target fulfillers leave the substrate
tree and become the first real out-of-tree plugin packages, consumed back
through the pip-pinned contract the 0.4.0 host shipped. Sockets, dispatch
engines, `PublicationAttempt`, and the Sane App Contract routes are untouched
(FR-008); no schema changes, no migrations, zero frontend changes. Pre-1.0,
BREAKING changes are permitted in MINOR releases per ADR_S0001.

### BREAKING

- **Blog built-ins extracted (in-tree code deleted)** —
  `app/plugins/builtin/blog_targets.py`, the entire `app/workspace/adapters/`
  package, and the `blog-targets` entry point are gone. The Ghost/Substack/
  Medium fulfillers now ship from the
  [sane-plugins](https://github.com/Tortu-Sane/sane-plugins) monorepo as two
  pip distributions: **`sane-plugin-publish` 0.1.0** (adapters + 3
  `core/publish` bindings) and **`sane-plugin-aggregate` 0.1.0** (3
  `core/aggregate` bindings over the same adapter classes).
- **Plugin ids renamed** — `blog-targets` → **`publish`** + **`aggregate`**
  (operator-visible in `GET /api/v1/plugins` and `SANE_PLUGINS_DISABLED`).
  The `blog-targets` id retires at 0.5.0; duplicate-id overlap cannot occur
  (deletion and first package release land in the same version).
- **Upgrade note — apps keep blog publishing by pinning + installing both
  packages.** Add to your app's `pyproject.toml`:

  ```toml
  [tool.sane.plugins]
  "sane-plugin-publish" = "0.1.0"
  "sane-plugin-aggregate" = "0.1.0"
  ```

  and install the distributions (pre-PyPI GitHub-install posture per
  ADR_S0001 — the pin gate also accepts these strings verbatim as pin
  values):

  ```text
  sane-plugin-publish   @ git+https://github.com/Tortu-Sane/sane-plugins@publish-v0.1.0#subdirectory=core/publish
  sane-plugin-aggregate @ git+https://github.com/Tortu-Sane/sane-plugins@aggregate-v0.1.0#subdirectory=core/aggregate
  ```

  Without pins + installs, 0.5.0 boots clean and degrades visibly: the
  plugin listing shows `design-agent` only; publishes to platform
  connections record SKIPPED rows; stats roll-ups carry the no-fulfiller
  detail. A pin naming an uninstalled distribution remains a hard
  `plugin.missing` startup failure. Absorb via the standard upgrade
  procedure: **flag → verify → fix → adopt**.

### Added

- **Consumption of external plugin dists in the dev environment** (research
  R6): `backend/pyproject.toml` gains a `plugins` dependency-group pinning
  both packages, `[tool.uv.sources]` path-editable entries against the
  sibling `sane-plugins` checkout, real `[tool.sane.plugins]` pins, and
  `[tool.uv] default-groups = ["dev", "plugins"]` — the backend suite now
  exercises the real packaged fulfillers end to end. Dev deps moved from the
  `dev` extra to the `dev` dependency-group (`uv sync` needs no `--extra`).
- Degradation pin-down suite (`tests/plugins/test_no_blog_plugins.py`) —
  bare-substrate boot, listing, resolution, SKIPPED/detail-text parity.

---

## [0.4.0] — 2026-07-04

The plugin-host release: plugins are now discovered via entry points, gated by
an explicit per-app pin allow-list, and bound to named/typed/versioned sockets
— with this, the substrate MVP is feature-complete. Purely additive (no
BREAKING section): a MINOR release per ADR_S0001. Like every release so far
this is private — release-certification per constitution Principle VI still
gates any go-public.

### Added

- **Plugin host** (backlog 1.2, spec 002, per ADR_S0013): entry-point
  discovery (`sane.plugins` group) gated by the consuming app's
  `[tool.sane.plugins]` pin allow-list (installed ≠ active); deterministic
  load order; per-plugin crash isolation at load / dispatch / route /
  shutdown seams with secret-free error summaries; opt-out flag
  `SANE_PLUGINS_DISABLED`; optional `SANE_PYPROJECT_PATH` pin-table
  override. Built-ins (Design Agent + new **`blog-targets`**) are re-homed
  onto the same discovery path.
- **Socket registry** (per ADR_S0003/S0004): named/typed/versioned
  extension points at `app/plugins/sockets/` — v1 catalog `core/publish` +
  `core/aggregate` (both FANOUT); host API (`register_socket` / `bind` /
  `resolve` / `dispatch_fanout`); caret-semantics version compatibility
  with visible degradation (`incompatible`/`invalid` bindings excluded,
  surfaced); `assert_fulfills` conformance helper for plugin authors;
  `TargetDescriptor`/`Modality`/`Maturity` on the manifest. The workspace
  publisher/aggregator now consume the sockets (the internal
  `_ADAPTER_REGISTRY` dispatch dict is gone).
- **`GET /api/v1/plugins` extension** (additive): every row gains
  `fulfills`, `targets`, and `status` (`loaded | failed | skipped |
  incompatible`, with skip reason and secret-free error summary).
- `BasePlugin` gains optional `fulfills` / `targets` / `api_router` /
  `api_prefix` ClassVars and an error-isolated `async shutdown()` hook.

### Changed

- **`GET /api/v1/plugins` now lists every discovered plugin** — failed,
  skipped, and incompatible rows appear alongside loaded ones (previously
  only successfully registered plugins were listed). Consumers rendering
  nav entries MUST filter on `status.state == "loaded"`; sane-core's own
  frontend client does (`frontend/lib/api/plugins.ts`).
- Plugin routes (Design Agent's `/api/v1/plugins/design-agent/*` included)
  are mounted by the host inside a route error boundary — unhandled plugin
  exceptions now return an attributed 500
  (`{"detail": "Plugin '<id>' failed to handle the request"}`) with no
  stack trace. FastAPI request-validation errors pass through the boundary
  unchanged and still return 422. Paths are unchanged.

### Deprecated

- `PluginManifest.capabilities` — superseded by socket `fulfills` +
  `targets`; retained through 0.x, removed at 1.0 (ADR_S0013 §3).

---

## [0.3.0] — 2026-07-03

The substrate-purity release: every helm-flavored identifier leaves the code.
Per the substrate ruling (sane must not care what derives from it), the "Helm
App Contract" namespace is renamed to the **Sane App Contract** as a **hard
cut** — no `helm-*` aliases are served, no dual-mounting, no compat window.
Zero external consumers exist (v0.2.0 was private), so this is the cheapest
this rename will ever be. This supersedes triage decisions D1/D2 (which kept
the helm URLs). Pre-1.0, BREAKING changes are permitted in MINOR releases per
ADR_S0001.

### BREAKING

- **Contract namespace renamed (hard cut, no aliases)** — the Helm App
  Contract is now the **Sane App Contract** (`docs/APP_CONTRACT.md`):
  - `/.well-known/helm-manifest.json` → `/.well-known/sane-manifest.json`
  - `/.well-known/helm-public-key` → `/.well-known/sane-public-key`
  - `/api/v1/helm/*` → `/api/v1/sane/*` (mount is constant-driven via
    `SANE_CONTRACT_PREFIX` in `app/api/v1/router.py`)
  - Manifest keys: `helm_api` → `sane_api`; `type: "helm-app"` →
    `"sane-app"`; `auth.type: "helm-sso"` → `"sane-sso"`
  - The registry now fetches `/.well-known/sane-manifest.json` from
    satellites and does NOT fall back to the old path — satellite apps must
    serve the new manifest path/shape before re-registering or health checks
    against manifest-advertised paths will use defaults.
- **`HELM_MODEL_PROVIDER` / `HELM_MODEL_NAME` removed** — deprecated v0.1.0,
  bridged through v0.2.0 per its own one-release term. `SANE_MODEL_PROVIDER` /
  `SANE_MODEL_NAME` are the only names read.
- **Session cookie renamed `helm_session` → `sane_session`** — existing
  browser cookies are ignored after upgrade, so **all active operator
  sessions are invalidated**; every operator logs in again once. (Two-phase
  cookie migration was deliberately skipped at private-release scale.)
- **Database schema/enum renames** — one additive, reversible Alembic
  migration (`20260703_1200_a7c3e5d9b1f4_rename_helm_identifiers_to_sane`):
  - `registered_apps.app_type` data: `'helm-app'` → `'sane-app'` (String-backed
    non-native enum; data UPDATE only)
  - stored `registered_apps.manifest` JSON rewritten (`helm_api` → `sane_api`,
    type/auth.type values)
  - `users.is_helm_admin` → `users.is_sane_admin` (also renamed in the `/me`
    API response and frontend)
  - table `helm_config` → `sane_config` (constraint names included; enum
    `AppType.HELM_APP` → `AppType.SANE_APP` in code)
  - Run `alembic upgrade head` before first boot on 0.3.0.
- **Config defaults renamed** — dev `DATABASE_URL` default `./helm.db` →
  `./sane.db`; SSO key default `./keys/helm_sso.pem` → `./keys/sane_sso.pem`.
  Unmigrated dev boxes get a fresh DB / miss the key at the old path: copy
  `helm.db` → `sane.db` and rename the keypair (or set `DATABASE_URL` /
  `SSO_PRIVATE_KEY_PATH` explicitly).
- **Ops names renamed** — docker-compose containers `helm_backend`/
  `helm_frontend` → `sane_*`, dev volume `helm_dev_db` → `sane_dev_db` (the
  old volume is orphaned — copy the DB file to migrate data), Dockerfile
  `helm` user → `sane`, CI image tags `helm-*:ci` → `sane-*:ci`.

### Changed

- `HelmContent` → `SaneContent`, `HelmConfig` → `SaneConfig`,
  `HelmModule`/`HelmDomain` → `SaneModule`/`SaneDomain` (frontend types), and
  a full docstring/comment/UI-string sweep to substrate voice — "Helm" now
  appears in this repo only in README exemplar pointers and changelog history.
- `docs/APP_CONTRACT.md` rewritten as the Sane App Contract (with a rename
  notice); ARCHITECTURE/SETUP/SECURITY/PLUGIN_DEV/DEPLOY/CLAUDE/AGENTS docs
  re-voiced and re-pointed at the `sane-dev` reference library (stale
  `helm-dev` GitHub links removed).
- `.specify/memory/constitution.md` amended (title de-branded; Principle IV
  cites the Sane App Contract) — see its Sync Impact block.
- `KICKOFF.md`, `BRAIN.md`, `_mockups/`, and `dev/ADR/ADR_0008` (superseded by
  sane-dev ADR_S0010) relocated to `_archive/` pending final disposition
  (mockups are Helm product artifacts targeted at tortu-apps/helm).

### Removed

- The `HELM_MODEL_*` deprecation shim in `config.py` (fields, fallback
  branches, `DeprecationWarning`s) and its `.env.example` note.

---

## [0.2.0] — 2026-07-03

Private release (release-certification per constitution Principle VI is pending;
no go-public). Ships the full auth-providers feature (spec 001) and the
DigitalOcean-droplet deployment MVP. HITL sign-off recorded in triage `sane/1`
(`sign_auth_gate`, 2026-07-01).

### Added

- **Auth providers (spec `001-auth-providers`, T001–T032)** — the substrate's
  full authentication surface: Google OAuth, Microsoft OAuth
  (tenant-configurable), and Resend-backed magic-link email login; account
  linking across login methods; provider/method discovery endpoint
  (`GET /api/v1/auth/providers`); per-method enable/disable configuration.
- **Auth frontend** — `/login`, `/auth/verify`, and `/auth/check-email` pages
  plus settings-page login-method management.
- **Deployment MVP (DigitalOcean droplet)** — production
  `docker-compose.prod.yml`, operator runbook (`DEPLOY.md`), deploy smoke-test
  script (`scripts/deploy-smoke-test.sh`), and CI deploy workflow.
- One additive Alembic migration
  (`20260617_…_auth_providers_nullable_hashed_password`) — additive-only, so
  this release is a MINOR per ADR_S0001 §1; no `BREAKING` entries.

### Changed

- `docs/SECURITY.md` — auth threat-model and security-posture updates for the
  new login surface.

### Security

- Enumeration defense on auth endpoints (uniform responses regardless of
  account existence).
- Rate limiting on magic-link issuance. Known accepted limitation (HITL gate
  Open-1): the limiter is per-worker, not global.
- Magic-link/audit records retained indefinitely with alert thresholds (HITL
  gate Open-2); Microsoft `tid` claim validated (HITL gate Open-3).

---

## [0.1.0] — 2026-06-12

The first tagged release of `sane-core`. Substrate naming is now canonical;
the package is installable as `sane-core` and ships with a stable factory
contract that distributions can build on.

### Added

- **`create_sane_app(*, title, description, extra_routers)` factory** — the
  canonical substrate entry point. Distributions pass their own `title`,
  `description`, and `extra_routers` to bootstrap their app on top of the
  substrate. Substrate-default title is `"Sane"`.
- **Unified Settings accessors** — `settings.model_provider` and
  `settings.model_name` prefer the new `SANE_MODEL_*` env vars and fall back
  to legacy `HELM_MODEL_*` with a `DeprecationWarning`. All sane-core code
  reads via the unified accessors so the env-var rename is transparent.
- **`/.well-known/helm-manifest.json` substrate self-identification** — the
  endpoint URL is preserved (per the Helm App Contract), but the body's
  `id`/`type` now advertise the substrate as `"sane-core"` (renamed from
  `"helm-core"`).
- **`CHANGELOG.md`** at the repo root (this file).
- **GitHub Actions release workflow** — on push of any `v*` tag, builds wheel
  + sdist from `backend/` and publishes them as artifacts on the corresponding
  GitHub Release.

### Changed

- **Package renamed** `helm-core` → `sane-core` in `pyproject.toml`.
  Distributions installing this substrate now `pip install sane-core` (or pin
  via git+tag for now, pending PyPI publish).
- **FastAPI app title** is no longer hardcoded to `"Helm"`; `create_sane_app()`
  takes a `title` keyword arg (default `"Sane"`).
- **`/.well-known/helm-manifest.json`** body — `id`/`type` from `"helm-core"`
  to `"sane-core"`; `auth.type` from `"helm-sso"` to `"sane-sso"`.
- **`SANE_MODEL_PROVIDER` / `SANE_MODEL_NAME`** are the canonical env var names
  for AI/Design Agent configuration. `HELM_MODEL_PROVIDER` / `HELM_MODEL_NAME`
  still work via the backward-compat bridge (with `DeprecationWarning`) until
  removed in v0.2.0.

### Deprecated

- **`create_app()`** — kept as an alias for `create_sane_app()` for one release.
  Remove call sites and migrate to `create_sane_app(...)` before v0.2.0.
- **`HELM_MODEL_PROVIDER` / `HELM_MODEL_NAME`** env vars — bridge logs a
  `DeprecationWarning` when read. Migrate to `SANE_MODEL_PROVIDER` /
  `SANE_MODEL_NAME` before v0.2.0.

### Substrate state at this release

All four originally-planned phases are functionally complete and well-tested:

- **Phase 1** Foundation: FastAPI app factory, uv-managed deps, SQLAlchemy 2.0
  async + Alembic, auth module (bcrypt + sessions + httpOnly cookies),
  Next.js 16 + React 19 + Tailwind 4 + shadcn/ui shell, Docker dev/prod,
  GitHub Actions CI + security
- **Phase 2** Connections Hub + Registry: Fernet-encrypted Connection model,
  delegated tokens, SSO JWT (RS256), `/.well-known/sane-public-key`,
  RegisteredApp tracking, manifest fetch, health polling
- **Phase 3** Workspace: Content models (Post/Tag/Media), Helm App Contract
  content endpoints, PlatformAdapter ABC (Ghost real; Substack/Medium stubs),
  Publisher fan-out, Analytics aggregator
- **Phase 4** Plugin System + Theme Engine + Design Agent: Theme CRUD with
  activation + per-user default seeding, Plugin registry with BasePlugin ABC,
  PydanticAI-backed Design Agent returning structured ThemeTokensProposal

**Tests**: 285 backend tests passing.

**What's still helm-shaped in this release** (extraction queued for post-MVP):

- Workspace, Content, and Design Agent modules ship inline with the substrate.
  These extract to `helm` (distribution layer) and `sane-plugins/core/` over the
  next several releases per the locked deconflation roadmap.
- Frontend pages include helm-flavored dashboard/workspace/content widgets.
  These move to distribution-provided slot fills per the locked socket pattern.

Distributions can install `sane-core 0.1.0` today and IGNORE the helm-shaped
extras; only the substrate primitives (auth, themes, plugins, connections,
registry) need to be consumed for a clean integration.

---

[Unreleased]: https://github.com/Tortu-Sane/sane-core/compare/v0.5.0...HEAD
[0.5.0]: https://github.com/Tortu-Sane/sane-core/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/Tortu-Sane/sane-core/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/Tortu-Sane/sane-core/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Tortu-Sane/sane-core/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Tortu-Sane/sane-core/releases/tag/v0.1.0
