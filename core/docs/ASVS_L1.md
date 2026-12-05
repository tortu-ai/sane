# OWASP ASVS Level 1 Checklist

> **Standard:** OWASP Application Security Verification Standard **5.0.0**,
> Level 1 (70 requirements).
> **Source:** the 5.0.0 release files in the OWASP ASVS GitHub repository
> (github.com/OWASP/ASVS, `5.0/docs_en/OWASP_Application_Security_Verification_Standard_5.0.0_en.csv`,
> rows with level 1), plus `5.0/en/0x92-Appendix-C_Cryptography.md` for the
> approved, legacy and disallowed algorithms. Read on 3 December 2026.
> **Checked against:** `main` at `4dcacae` (3 December 2026). Rows V5.2.1
> to V5.3.1, V6.2.1 to V6.3.1 and V15.1.1 to V15.2.1 re-checked on
> 5 December 2026 with the password change and common-password check
> (branch `claude/asvs-password-rules`).

This is a code checklist: it says what Sane's source does for each ASVS Level 1
requirement and where to see it. It does not audit any running server. Checks
of a live deploy (its TLS, certificates, headers, logs) belong in a private
operations repository, not here.

## Scope

- **In scope:** the sane-core backend (`core/backend/sane_core`), the core
  screens (`core/frontend`) and the bundled deploy files (`core/deploy`).
- **Out of scope:** the `sane` CLI (a developer tool), plugins under
  `plugins/`, apps built on Sane, and live servers.

## How to read it

- **Status** is one of **Met**, **Met once #N merges** (only an open pull
  request supplies it), **Partly met**, **Not met** or **N/A** (with the
  reason).
- **Evidence** names files, functions and tests on `main`. Paths are short:
  `sane_core/...` and `tests/...` are under `core/backend/`, `frontend/...`
  is `core/frontend/`, `deploy/...` is `core/deploy/` and `docs/...` is
  `core/docs/`. A test is written `file::test_name`, and `checks::test_name`
  is a check in `sane_core/testing/asvs/checks.py` that apps can run too.
- **Open PRs** notes open pull requests that change the answer or add to the
  evidence. None is open against this list at the commit above: the pull
  requests an earlier version named have merged, and their changes are in the
  Evidence column.

## Summary

| Status | Count |
|---|---|
| Met | 50 |
| Met once #N merges | 0 |
| Partly met | 11 |
| Not met | 0 |
| N/A | 9 |
| **Total** | **70** |

The Partly met rows are collected under [Gaps](#gaps).

## Automated tests

Every test that checks a row carries the marker `@pytest.mark.asvs("<ID>")`.
From `core/backend`, `uv run pytest -m asvs` runs them all. 39 of the 50 Met
rows have at least one; the other 11, and every row that isn't Met, are in
[Checks a person makes](#checks-a-person-makes). The checks over HTTP can run
against an app built on Sane: see [`ASVS_Tests.md`](./ASVS_Tests.md).

## V1 Encoding and Sanitization

| ID | Requirement | Status | Evidence on main | Open PRs |
|---|---|---|---|---|
| V1.2.1 | Encode output for the context it lands in (HTML, attributes, CSS, headers). | Met | The API answers JSON only (FastAPI); the screens render through React, which escapes text. The invite email escapes every value (`sane_core/tenancy/router.py`, `html.escape`). Theme CSS values must pass `sane_core/render/css.py` `validate_css_tokens`. The sign-in email puts its link in unescaped (`sane_core/auth/email/resend.py` `_render_html`), but the link is built only from configuration and a hex token (`magic_link._build_link`). Test `tests/test_render_gate.py::test_themes_api_rejects_malicious_css_end_to_end`. ESLint and Semgrep rules fail CI on raw HTML sinks (`frontend/eslint.config.mjs`, `.semgrep/xss.yml`). | |
| V1.2.2 | Encode untrusted data in URLs, and allow only safe URL schemes. | Met | `sane_core/net/links.py` `validate_link` and the `SafeLink` type (http and https only, no user name or password). The HTML sanitizer allows only http, https and mailto links, and drops `//host`-style links that read as relative (`sane_core/security/html.py` `LINK_SCHEMES`, `url_allowed`). Post-sign-in targets are re-checked as app-relative (`sane_core/plugins/builtin/oauth_connect/flows.py` `validated_next`). Tests `tests/test_net_links.py::test_refuses_other_links`, `tests/test_render_gate.py::test_safehtml_strips_javascript_scheme_href`, `tests/test_html_profiles.py::test_link_that_leaves_the_site_dropped_in_both`, `tests/auth/test_oauth_google.py::test_callback_rejects_sealed_cookie_scheme_relative_next`. | |
| V1.2.3 | Escape data in generated JavaScript and JSON. | Met | JSON is only ever serialized by FastAPI and Pydantic, never built as a string. No script is generated: the strict policy is `script-src 'none'` (`sane_core/render/response.py` `STRICT_CSP`). Tests `tests/test_render_gate.py::test_csp_header_present_on_response`, `checks::test_api_responses_forbid_scripts`. | |
| V1.2.4 | Use parameterized queries or an ORM against database injection. | Met | SQLAlchemy ORM and Core expressions. The few `text()` statements are fixed strings with bound parameters (`sane_core/demo/service.py`, `sane_core/migrations.py`), except one `CREATE SCHEMA` built from a schema name that `_own_schema` checks against `[a-z][a-z0-9_]*`; there is no `exec_driver_sql`. Group-scoped reads go through `sane_core/tenancy/filter.py` `scope_to_tenant`. Test `tests/test_asvs_core.py::test_sql_text_is_never_built_from_input`. | |
| V1.2.5 | Protect operating system command calls against injection. | N/A | `sane_core` runs no operating system commands (no `subprocess` or `os.system`). | |
| V1.3.1 | Sanitize untrusted HTML with a well-known library. | Met | One sanitizer, `sane_core/security/html.py` `sanitize` (nh3 allowlist, `docs/adr/ADR_S0017_HTML_Sanitizer_nh3.md`), with a `USER_HTML` profile for user HTML (`sanitize_html`) and a `POST_BODY` profile behind `sane_core/render/sanitizer.py` `SafeHtml`; content sanitizes `body_html` on write and on read (`sane_core/content/schemas.py`). The frontend renders user HTML only through its `SafeHtml` component. Tests `tests/test_security_html.py`, `tests/test_html_profiles.py`, `tests/test_render_gate.py::test_safehtml_neutralizes_script_and_event_handlers`, `::test_content_api_neutralizes_xss_end_to_end`. | |
| V1.3.2 | Avoid `eval()` and other dynamic code execution. | Met | No `eval`, `exec` or `new Function` in `sane_core` or in `frontend/app`, `frontend/components` and `frontend/lib`. Markdown blocks render through react-markdown without `rehype-raw` (`frontend/components/plugin-page/blocks/ProseBlock.tsx`). Semgrep rules (`.semgrep/`) check it in CI. Test `tests/test_asvs_core.py::test_no_dynamic_code_execution` (the backend). | |
| V1.5.1 | Configure XML parsers to refuse external entities (XXE). | N/A | Sane parses no XML; no XML library is imported in `sane_core`. | |

## V2 Validation and Business Logic

| ID | Requirement | Status | Evidence on main | Open PRs |
|---|---|---|---|---|
| V2.1.1 | Document the input validation rules for each data item. | Partly met | The rules live in the Pydantic request models (for example `sane_core/auth/schemas.py`, `sane_core/connections/schemas.py`) and in the settings validators (`sane_core/config.py`), and they show in the OpenAPI schema, which is served outside production only (`sane_core/main.py`). There is no written list of validation rules beyond the code. | |
| V2.2.1 | Validate input against allowlists, patterns, ranges or an expected structure. | Met | Pydantic constraints on every body: `RegisterRequest` length limits, `MagicLinkVerify` 64-hex pattern, `ProfileUpdate` with `extra="forbid"` and a language allowlist (`sane_core/users/languages.py`), `SafeLink`. Tests `tests/test_auth_router.py::test_register_rejects_invalid_email`, `tests/users/test_languages.py`. Also `checks::test_the_api_validates_bodies_itself`. | |
| V2.2.2 | Enforce validation at a trusted service layer, not only in the client. | Met | Every API body is a Pydantic model checked in the backend. The login form's Zod schema (`frontend/app/login/page.tsx`) is there for usability only. Test `checks::test_the_api_validates_bodies_itself`. | |
| V2.3.1 | Run business flows only in their expected order, without skipped steps. | Met | The OAuth callback needs the sealed state cookie from its start step (`sane_core/plugins/builtin/oauth_connect/oauth.py` `callback`). With two-step sign-in on, every sign-in method leaves a pending session that signs nobody in until `POST /api/v1/auth/two-step/verify` takes a code (`sane_core/auth/two_step_router.py`). Magic links are single use (`magic_link.claim_token`). Invites and join requests move only from pending to accepted or approved (`sane_core/tenancy/groups.py`). Tests `tests/auth/test_oauth_google.py::test_callback_tampered_state_redirects_with_invalid`, `tests/auth/test_magic_link.py::test_verify_second_use_returns_neutral_401`, `tests/tenancy/test_join_requests.py`. | |

## V3 Web Frontend Security

| ID | Requirement | Status | Evidence on main | Open PRs |
|---|---|---|---|---|
| V3.2.1 | Stop browsers rendering a response in the wrong context. | Met | API responses carry `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, a `default-src 'none'` policy and `Cross-Origin-Resource-Policy: same-site` from `SecurityHeadersMiddleware` (`sane_core/render/response.py`); `render_html` is the only HTML producer. The screens send a CSP with a fresh nonce per request (`frontend/middleware.ts`, `frontend/lib/security/headers.ts`) and `nosniff`, `X-Frame-Options: DENY`, Referrer-Policy, Permissions-Policy and the Cross-Origin-* policies on every route, static files included (`frontend/next.config.ts`), from `@tortu-ai/sane-ui/security` (#52). The headers come from the apps, so the nginx HTTPS server's own `add_header` (`deploy/docker/nginx.https.conf`) no longer matters for them. Tests `tests/test_security_defaults.py::test_hardening_headers_on_every_response`, `tests/test_render_gate.py::test_csp_header_present_on_response`, `frontend/test/security-headers.test.ts`, `ui/test/security.test.ts`, and `frontend/e2e/headers.spec.ts` (headers on a page, a static file, the sign-in redirect and the API; every server-rendered script carries the nonce; no CSP violations on the main pages). Styles keep `'unsafe-inline'`. | |
| V3.2.2 | Show text with safe rendering, never as HTML. | Met | The screens render text through React, which escapes it; the only `dangerouslySetInnerHTML` is in `frontend/components/security/SafeHtml.tsx`, which takes only HTML the backend sanitized, and ESLint (`frontend/eslint.config.mjs`) and Semgrep (`.semgrep/xss.yml`) fail CI on any other; `ProseBlock.tsx` renders Markdown without raw HTML. | |
| V3.3.1 | Cookies have `Secure` and a `__Host-` or `__Secure-` name prefix. | Partly met | `sane_session` and `oauth_state` are httpOnly and SameSite=Lax, and `Secure` in production only (`sane_core/auth/router.py` `_set_session_cookie`, `sane_core/plugins/builtin/oauth_connect/flows.py` `set_state_cookie`). Neither name has a `__Host-` or `__Secure-` prefix. | |
| V3.4.1 | Send HSTS on every response with a max-age of at least a year. | Met | The backend sends HSTS with a one-year max-age in production (`sane_core/render/response.py` `_hardening_headers`, switched on in `sane_core/main.py`); the bundled nginx HTTPS server sends a two-year max-age with `includeSubDomains` (`deploy/docker/nginx.https.conf`). Test `tests/test_security_defaults.py::test_hsts_when_asked_and_handler_headers_win`. Test `tests/test_asvs_core.py::test_production_app_sends_hsts_for_at_least_a_year`. | |
| V3.4.2 | Fix the CORS allowed origin, or check it against an allowlist. | Met | `CORSMiddleware` takes `ALLOWED_ORIGINS` (`sane_core/main.py`); production refuses wildcards and plain-http origins (`sane_core/config.py` `_validate_origins`). Tests `tests/test_config.py::test_cors_wildcard_rejected_in_production`, `tests/test_security_defaults.py::test_production_refuses_non_https_origins`. Also `checks::test_cors_answers_only_listed_origins`. | |
| V3.5.1 | Check that state-changing cross-origin requests come from the app (CSRF). | Met | `OriginCheckMiddleware` (`sane_core/security/csrf.py`) refuses a POST, PUT, PATCH or DELETE whose `Origin` (or `Referer`) is not allowed, on top of the SameSite=Lax cookie. A request with neither header passes, since only non-browser clients send that. The one exemption is a POST to the OAuth sign-in callback (`SIGN_IN_CALLBACK_PATHS`), which checks the sealed state cookie and PKCE verifier instead. Tests `tests/test_security_defaults.py::test_unsafe_request_from_another_origin_is_refused`, `::test_origin_wins_over_referer`. Also `checks::test_cross_origin_state_changes_are_refused`. | |
| V3.5.2 | If CORS preflight is the CSRF defence, make sure it can't be skipped. | N/A | Sane doesn't rely on preflight; it checks the origin of every unsafe request (V3.5.1). | |
| V3.5.3 | Use POST, PUT, PATCH or DELETE for sensitive actions, not GET. | Met | Sign-in, logout, profile, group, invite, connection and key changes are POST, PATCH or DELETE routes (for example `sane_core/auth/router.py` `logout`). The GET routes that start or finish an OAuth flow need the sealed state cookie (`oauth.py` `authorize` and `callback`, `connect.py`). Test `checks::test_sign_in_and_sign_out_refuse_get`. | |

## V4 API and Web Service

| ID | Requirement | Status | Evidence on main | Open PRs |
|---|---|---|---|---|
| V4.1.1 | Every response body has a matching Content-Type, with a charset where needed. | Met | JSON through FastAPI (`application/json`), errors through `sane_core/errors.py` `error_response`, HTML only through `render_html` (`text/html; charset=utf-8`), the SSO public key as `application/x-pem-file` (`sane_core/api/v1/well_known.py`). Tests `tests/test_render_gate.py::test_render_html_sets_strict_csp`, `tests/test_auth_sso.py::test_public_key_endpoint_serves_pem`, `checks::test_responses_have_a_json_content_type`. | |
| V4.4.1 | Use WSS for every WebSocket. | N/A | Sane has no WebSocket endpoints. | |

## V5 File Handling

| ID | Requirement | Status | Evidence on main | Open PRs |
|---|---|---|---|---|
| V5.2.1 | Accept only file sizes the app can process. | Met | The one upload route is the profile picture, `POST /api/v1/auth/me/picture` (`sane_core/users/picture_router.py`). `read_upload` refuses a declared `Content-Length` over 10 MB plus 64 KB of multipart framing before reading, counts the body as it arrives and stops past that cap, takes one file part and no other fields, and refuses a file over `MAX_UPLOAD_BYTES` (10 MB) with a 413 `picture_too_large`. `process_picture` (`sane_core/users/picture.py`) reads the dimensions from the header and refuses more than `MAX_PIXELS` (50 megapixels) before decoding any pixel (the decompression-bomb guard), with Pillow's own guard behind it. Uploads are rate limited (`RATE_LIMIT_ACCOUNT_PICTURE`). The bundled nginx caps request bodies at 2 MB (`deploy/docker/nginx.https.conf`), below the route's 10 MB. Tests `tests/users/test_picture.py::test_oversized_upload_is_refused` (also the declared length), `::test_too_many_pixels_upload`, `::test_too_many_bytes_is_refused_before_decoding`, `::test_too_many_pixels_is_refused_from_the_header`. | |
| V5.2.2 | Check an accepted file's extension and contents. | Partly met | The contents are checked: Pillow may try only JPEG, PNG, WebP, GIF, AVIF and HEIC (`ACCEPTED_FORMATS`), whatever the name or content type says; anything else is a 422 `picture_unreadable`; and the picture is re-written (decoded, cropped and re-encoded as WebP from fresh pixels, with no metadata), so the upload's own bytes are never stored. The extension is not checked: the file name is ignored by design (`test_png_upload_with_a_lying_name_and_type` accepts a PNG named `me.gif` sent as `text/plain`), and only the re-written WebP is stored and served. Tests `tests/users/test_picture.py::test_garbage_upload_is_refused_in_the_envelope` (SVG markup named `x.jpg`), `::test_a_format_outside_the_list_is_refused` (BMP), `::test_garbage_is_refused`. | |
| V5.3.1 | Never execute uploaded files kept in a public folder. | Met | Pictures go to the media store (`sane_core/storage`), under `MEDIA_STORE_DIR` (default `./data/media`), named by generated ids (V5.3.2); no web server serves that folder (nginx serves only the ACME challenge folder from disk, `deploy/docker/nginx.conf`). They are served only by `GET /api/v1/auth/me/picture` (`picture_response`): always the re-written WebP, `Content-Type: image/webp`, `X-Content-Type-Options: nosniff`, `Content-Disposition: inline; filename="picture.webp"`, under the API's `default-src 'none'` policy. Test `tests/users/test_picture.py::test_upload_then_fetch_both_sizes`. | |
| V5.3.2 | Build file paths from generated ids, not user-supplied names. | Met | Stored files are named by generated ids that are checked before any file access (`sane_core/storage/media_store.py` `_new_storage_id`, `_is_valid_storage_id`). URLs a user gives are checked before Sane fetches them (`sane_core/net/url_guard.py` `check_outbound_url`). Tests `tests/storage/test_media_store.py::test_bad_storage_ids_never_touch_the_filesystem`, `tests/test_registry_ssrf.py`. | |

## V6 Authentication

| ID | Requirement | Status | Evidence on main | Open PRs |
|---|---|---|---|---|
| V6.1.1 | Document how rate limits and anti-automation stop brute force, and how they avoid malicious lockout. | Partly met | `docs/SECURITY.md` ("Rate limits", "Magic link rate limiting", "Deploy-Time Decisions") gives the limits and their `RATE_LIMIT_*` settings, two-step codes included. It doesn't say how malicious account lockout is avoided (the limits are keyed by IP, so there is no per-account lockout) or how credential stuffing from many addresses is handled. | |
| V6.2.1 | Passwords are at least 8 characters (15 recommended). | Met | `MIN_LENGTH = 8` in `sane_core/auth/passwords.py`, used by `RegisterRequest.password` and `PasswordChangeRequest.new_password` (`sane_core/auth/schemas.py`). Tests `tests/test_auth_router.py::test_register_rejects_short_password`, `tests/auth/test_password_change.py::test_weak_new_passwords_are_refused`. The 15-character recommendation is not enforced. Also `checks::test_passwords_need_8_characters`. | |
| V6.2.2 | Users can change their password. | Met | `POST /api/v1/auth/me/password` (`sane_core/auth/router.py` `change_my_password`, `sane_core/auth/service.py` `change_password`) for a signed-in user; on success every other session of the user ends and this one stays, and `user.password.change` is recorded. An account with no password (Google, Microsoft or magic link) gets a 409 `no_password`. The account page has the form (`frontend/components/account/Password_Section.tsx`, shown when password sign-in is on). Tests `tests/auth/test_password_change.py::test_change_password_then_sign_in_with_the_new_one`, `::test_other_sessions_end_and_this_one_stays`, `::test_signed_out_callers_get_401`, `::test_an_account_without_a_password_gets_a_clear_error`, `frontend/test/password-change.test.ts`. Also `checks::test_password_change_needs_the_current_password`. | |
| V6.2.3 | Changing a password needs the current and the new password. | Met | `PasswordChangeRequest` requires `current_password` and `new_password` (`extra="forbid"`); the current one is checked the way sign-in checks it (`verify_and_upgrade_password`). A wrong one is a 403 `wrong_password` (not 401, which would sign the screens out), changes nothing, is recorded as `user.password.change_fail` and counts against `RATE_LIMIT_PASSWORD_CHANGE` per IP and per user. Tests `tests/auth/test_password_change.py::test_wrong_current_password_changes_nothing`, `::test_current_password_is_required`, `::test_wrong_guesses_are_rate_limited`. Also `checks::test_password_change_needs_the_current_password`. | |
| V6.2.4 | Check new passwords against at least the top 3000 common passwords. | Met | `check_new_password` (`sane_core/auth/passwords.py`) runs wherever a password is set: sign-up (`register`) and the password change; Sane has no password reset. It refuses, with a 422 `password_too_common`, a password on the bundled list `sane_core/auth/data/common_passwords.txt`: the 39,329 entries of 8 or more characters (the ones that meet the length rule) among the top 100,000 of SecLists' `xato-net-10-million-passwords-100000.txt` (MIT; source, cut and licence in `common_passwords.LICENSE` and `THIRD_PARTY_NOTICES`). The comparison ignores case and outer spaces; the list is read once and ships in the wheel. Tests `tests/auth/test_common_passwords.py` (the list's size and length, case, sign-up), `tests/auth/test_password_change.py::test_weak_new_passwords_are_refused`. Also `checks::test_common_passwords_are_refused`, `checks::test_password_change_needs_the_current_password`. | |
| V6.2.5 | Allow passwords of any composition, with no character-class rules. | Met | Only length and the common-password list are checked (`sane_core/auth/passwords.py`), no character classes; the login form's Zod schema checks presence only (`frontend/app/login/page.tsx`). Test `checks::test_passwords_of_any_composition_are_accepted`. | |
| V6.2.6 | Password fields use `type=password`. | Met | The password inputs in `frontend/app/login/page.tsx` and the account page's password change (`frontend/components/account/Password_Section.tsx`) have `type="password"`. | |
| V6.2.7 | Allow paste, browser password helpers and password managers. | Met | The login form and the password change set `autoComplete` to `current-password` or `new-password` and block no paste (`frontend/app/login/page.tsx`, `frontend/components/account/Password_Section.tsx`). | |
| V6.2.8 | Verify the password exactly as typed, with no truncation or case change. | Met | `sane_core/auth/service.py` `hash_password` and `verify_and_upgrade_password` pass the password unchanged to Argon2id (pwdlib); more than 256 characters is refused with a 422, never cut. An account still on a legacy bcrypt hash is subject to bcrypt's 72-byte input limit until its next sign-in rehashes it. Test `tests/test_auth_router.py::test_login_upgrades_a_legacy_bcrypt_hash`. Also `checks::test_password_is_checked_exactly_as_typed`. | |
| V6.3.1 | Implement the documented controls against credential stuffing and brute force. | Met | `rate_limit("login")` and `rate_limit("register")` on the password routes (`sane_core/auth/router.py`, `sane_core/security/ratelimit.py`), per-IP and per-user limits on the password change's current-password check (`RATE_LIMIT_PASSWORD_CHANGE`), limits on magic-link verify, per-email and per-IP windows on magic-link requests (`magic_link._check_rate_limits`), and per-IP and per-user limits on two-step codes (`RATE_LIMIT_TWO_STEP`). Tests `tests/test_security_ratelimit.py::test_login_is_rate_limited`, `::test_register_is_rate_limited`, `::test_magic_link_verify_is_rate_limited`, `tests/auth/test_password_change.py::test_wrong_guesses_are_rate_limited`. Counts are per worker unless `RATE_LIMIT_STORAGE_URI` is set. Also `checks::test_repeated_failed_sign_ins_are_rate_limited`. | |
| V6.3.2 | No default accounts such as root or admin. | Met | Migrations seed roles and a config row but no user (`alembic/versions/`); admin rights are granted to a named user with `python -m sane_core.cli admin grant` (`sane_core/cli/admin.py`). With `DEMO` on, the demo seed adds shared demo accounts and a one-click demo sign-in (`sane_core/auth/demo.py`); with it off that route doesn't exist. Tests `tests/test_asvs_core.py::test_migrations_create_no_accounts`, `checks::test_no_default_accounts_sign_in`. | |
| V6.4.1 | System-made sign-in codes are random, expire soon or after first use, and never become the long-term password. | Met | Sane makes no initial passwords. Magic-link tokens: `secrets.token_hex(32)`, 15 minutes, single use, SHA-256 at rest (`magic_link.issue_token`, `claim_token`). Two-step recovery codes: 80 bits, single use, SHA-256 at rest (`sane_core/auth/two_step.py`). Invite tokens: `secrets.token_urlsafe(32)`, 7 days, single use (`sane_core/tenancy/groups.py`). Tests `tests/auth/test_magic_link.py::test_verify_second_use_returns_neutral_401`, `::test_verify_expired_token_returns_neutral_401`, `tests/tenancy/test_groups.py::test_unusable_invites_look_the_same`. | |
| V6.4.2 | No password hints or secret questions. | Met | Sane has no hint or security-question feature. | |

## V7 Session Management

| ID | Requirement | Status | Evidence on main | Open PRs |
|---|---|---|---|---|
| V7.2.1 | Verify session tokens in a trusted backend. | Met | `sane_core/auth/deps.py` `get_current_user` looks up the token's SHA-256 in the database (`sane_core/auth/service.py` `get_session_by_token`). The frontend's `middleware.ts` only checks the cookie exists; the backend checks every call. Test `tests/test_auth_router.py::test_me_with_invalid_cookie_returns_401`. Also `checks::test_forged_session_tokens_are_refused`. | |
| V7.2.2 | Use dynamically generated session tokens, not static API keys. | Met | A random reference token per session (`create_session`). Service keys (`sane_core/service_keys/`) are for machine clients and are never user sessions. Tests `tests/test_auth_router.py::test_login_creates_new_session_each_time`, `checks::test_each_sign_in_gets_a_new_random_session_token`. | |
| V7.2.3 | Reference tokens are unique, from a CSPRNG, with at least 128 bits. | Met | `generate_session_token` is `secrets.token_hex(32)` (256 bits). Tests `tests/test_auth_service.py::test_generate_session_token_is_64_hex_chars`, `::test_generate_session_token_is_unique`. Also `checks::test_each_sign_in_gets_a_new_random_session_token`. | |
| V7.2.4 | Issue a new session token at sign-in and end the current one. | Partly met | Every sign-in method creates a new session and token (`create_session`; test `tests/test_auth_router.py::test_login_creates_new_session_each_time`). When two-step sign-in completes, the pending session's token is replaced (`complete_two_step_session`). A session cookie the browser already held is not ended when it signs in again (password `login`, magic-link `verify_link`, OAuth `_sign_in`). | |
| V7.4.1 | Logout and expiry stop any further use of the session. | Met | `logout` deletes the session row (`delete_session_by_token`); expiry is checked on every read (`Session.is_expired`). Tests `tests/test_auth_router.py::test_logout_invalidates_session`, `::test_me_with_expired_session_returns_401`. Also `checks::test_logout_ends_the_session_on_the_server`. | |
| V7.4.2 | Disabling or deleting an account ends all its sessions. | Met | `sane_core/users/service.py` `soft_delete_user` deletes every session; `get_session_by_token` refuses a deleted user's session; `AccountDeletedError` stops every sign-in method. `POST /api/v1/auth/me/delete` erases the caller's data and ends every session (`sane_core/users/router.py` `delete_me`). Tests `tests/users/test_soft_delete.py::test_soft_delete_ends_sessions_revokes_invites_and_keeps_rows`, `::test_a_leftover_session_no_longer_authenticates`, `::test_no_sign_in_path_opens_a_session`. Also `tests/users/test_account_routes.py::test_delete_my_data_erases_everything_and_signs_me_out`, `checks::test_account_deletion_ends_every_session`. | |

## V8 Authorization

| ID | Requirement | Status | Evidence on main | Open PRs |
|---|---|---|---|---|
| V8.1.1 | Document the function-level and data-level authorization rules. | Partly met | The rules are written in code docstrings (`sane_core/access/registry.py`, `sane_core/access/checker.py`, `sane_core/tenancy/filter.py`) and in parts of `docs/DATA_MODEL.md` (service keys, join requests). `docs/SECURITY.md` gives the group isolation rules and the admin permissions that need two-step sign-in. No document lists each role's permissions. | |
| V8.2.1 | Restrict function-level access to consumers with explicit permission. | Met | `require_permission` (`sane_core/access/deps.py`) and `check_permission` (`sane_core/access/checker.py`); developer tools need `is_sane_admin` (`sane_core/dev/deps.py` `require_dev_tools`); service keys need `require_service_permission` (`sane_core/service_keys/deps.py`); the admin routes need `SaneAdmin` (`sane_core/admin/router.py`); admins need two-step sign-in (`sane_core/auth/two_step.py` `require_admin_two_step`); signed-in routes take `CurrentUser`. Tests `tests/access/test_checker.py::test_roles_decide`, `::test_non_members_and_other_statuses_are_refused`, `::test_unknown_permission_raises`. Also `tests/admin/test_access_and_users.py::test_users_need_a_super_admin`, `tests/auth/test_two_step_admins.py::test_super_admin_needs_two_step_for_the_admin_pages`, `::test_group_admin_needs_two_step_for_admin_permissions`, `checks::test_admin_routes_refuse_people_who_are_not_admins`. | |
| V8.2.2 | Restrict data access to permitted items (IDOR, BOLA). | Met | Group rows are read through `scope_to_tenant` (`sane_core/tenancy/filter.py`) behind `TenancyMiddleware` (`sane_core/tenancy/middleware.py`); connections are filtered by owner (`sane_core/connections/service.py` `list_connections`, `get_connection`). Tests `tests/tenancy/test_isolation.py::test_scoped_reads_are_tenant_isolated_over_http`, `tests/tenancy/test_adversarial.py::test_cross_persona_same_tenant_is_absent`, `tests/test_connections_router.py::test_get_others_connection_returns_404`. The "Tenant isolation" CI job runs a route-driven suite, `tests/isolation/test_group_routes.py`. | |
| V8.3.1 | Enforce authorization in a trusted service layer, not in the client. | Met | Every check above runs in the backend. The frontend's `middleware.ts` only sends signed-out visitors to `/login` and is not a control. Test `checks::test_admin_routes_refuse_people_who_are_not_admins`. | |

## V9 Self-contained Tokens

| ID | Requirement | Status | Evidence on main | Open PRs |
|---|---|---|---|---|
| V9.1.1 | Check a token's signature before trusting its contents. | Met | OIDC ID tokens are checked against the provider's key set before any claim is read (`sane_core/plugins/builtin/oauth_connect/oauth.py` `_verify_id_token`); SSO tokens by `sane_core/auth/sso.py` `validate_token` (PyJWT). Tests `tests/auth/test_oauth_google.py::test_callback_bad_id_token_signature_redirects_with_invalid`, `tests/test_auth_sso.py::test_token_forged_signature_rejected`. | |
| V9.1.2 | Allow only listed algorithms per context, never `none`. | Partly met | SSO pins `algorithms=["RS256"]` (`sso.validate_token`). `_verify_id_token` passes no algorithm list and relies on the JOSE library's default set. | |
| V9.1.3 | Take verification keys only from trusted, preconfigured sources. | Met | Each provider's key-set URL is fixed in code (`oauth.py`, the Google entry and `_microsoft_provider`), never read from a token header. The SSO key comes from the configured `SSO_PRIVATE_KEY_PATH` (`sso.ensure_keypair`), which refuses to generate keys in production. Test `tests/test_auth_sso.py::test_ensure_keypair_fails_loudly_in_production`. | |
| V9.2.1 | Accept a token only within its validity time span. | Met | ID tokens: `exp` is required and checked with zero leeway (`_verify_id_token`); SSO: PyJWT checks `exp` (`validate_token`). Tests `tests/auth/test_oauth_google.py::test_callback_expired_id_token_redirects_with_invalid`, `tests/test_auth_sso.py::test_expired_token_rejected`. | |

## V10 OAuth and OIDC

| ID | Requirement | Status | Evidence on main | Open PRs |
|---|---|---|---|---|
| V10.4.1 | Authorization server: exact-match redirect URI allowlist per client. | N/A | Sane is an OAuth client (Google and Microsoft sign-in, connections), not an authorization server. The SSO helper (`sane_core/auth/sso.py` `issue_token`) mints tokens but has no authorization endpoint, codes or refresh tokens, and no route calls it. | |
| V10.4.2 | Authorization server: authorization codes are single use. | N/A | Not an authorization server (V10.4.1). | |
| V10.4.3 | Authorization server: authorization codes are short-lived. | N/A | Not an authorization server (V10.4.1). | |
| V10.4.4 | Authorization server: each client gets only the grants it needs, never implicit or password. | N/A | Not an authorization server (V10.4.1). | |
| V10.4.5 | Authorization server: guard against refresh token replay for public clients. | N/A | Not an authorization server (V10.4.1). | |

## V11 Cryptography

| ID | Requirement | Status | Evidence on main | Open PRs |
|---|---|---|---|---|
| V11.3.1 | No insecure block modes (ECB) or weak padding such as PKCS#1 v1.5. | Partly met | Encryption is Fernet only (`cryptography`): no ECB and no RSA encryption. SSO tokens are signed RS256 (`sane_core/auth/sso.py` `ALGORITHM`), which is RSASSA-PKCS1-v1_5; ASVS 5.0 Appendix C lists that signature scheme as disallowed. | |
| V11.3.2 | Use only approved ciphers and modes, such as AES-GCM. | Partly met | Fernet (AES-128-CBC with HMAC-SHA256, encrypt-then-MAC) protects stored connection credentials (`sane_core/connections/crypto.py`), the OAuth state cookie (`flows._fernet`) encrypted media (`EncryptedFileMediaStore`) and two-step secrets. It is authenticated, but Appendix C lists AES-128 and CBC as legacy, not approved. | |
| V11.4.1 | Use only approved hash functions; never MD5. | Met | SHA-256 for stored token hashes (`hash_session_token`, magic-link `_hash_token`, `hash_service_key`, invite tokens), HMAC-SHA256 inside Fernet, Argon2id for passwords (`hash_password`); no MD5 or SHA-1 in `sane_core`. Tests `tests/test_auth_service.py::test_hash_password_produces_argon2id_output`, `::test_hash_session_token_matches_sha256`, `tests/test_asvs_core.py::test_no_md5_or_sha1`. | |

## V12 Secure Communication

| ID | Requirement | Status | Evidence on main | Open PRs |
|---|---|---|---|---|
| V12.1.1 | Enable only TLS 1.2 and 1.3, preferring the newest. | Met | `deploy/docker/nginx.https.conf` sets `ssl_protocols TLSv1.2 TLSv1.3`. | |
| V12.2.1 | Use TLS for all client connections, with no fallback to plain HTTP. | Met | Port 80 answers only the ACME challenge and redirects everything else to HTTPS (`deploy/docker/nginx.conf`); HSTS (V3.4.1); production refuses plain-http origins (`sane_core/config.py` `_validate_origins`). Outbound calls in code (email provider, OAuth providers) use https URLs. | |
| V12.2.2 | Use publicly trusted certificates. | Met | The bundled HTTPS server expects Let's Encrypt certificates (`deploy/docker/nginx.https.conf`, `core/DEPLOY.md`). | |

## V13 Configuration

| ID | Requirement | Status | Evidence on main | Open PRs |
|---|---|---|---|---|
| V13.4.1 | Deploy without source control metadata such as `.git`. | Met | The images copy only the backend and frontend source folders (`deploy/docker/Dockerfile.backend`, `deploy/docker/Dockerfile.frontend`), so no `.git` folder reaches them; nginx serves no files from disk except the ACME challenge folder (`deploy/docker/nginx.conf`). | |

## V14 Data Protection

| ID | Requirement | Status | Evidence on main | Open PRs |
|---|---|---|---|---|
| V14.2.1 | Keep sensitive data out of URLs and query strings. | Partly met | Session tokens travel only in the cookie, service keys only in the `Authorization` header (`sane_core/service_keys/deps.py`), and Sane's own access log records the route template, not the path or query (`sane_core/observability/access.py`). But the emailed magic-link token and the invite token sit in query strings (`magic_link._build_link`, `sane_core/tenancy/router.py`); both are single use, and the verify page sends the token to the API by POST (`frontend/app/auth/verify/page.tsx`). Every form in the screens posts, so a sign-in form submitted before its script loads can't put the email or password in the URL (#52; `frontend/test/forms-post.test.ts`, `frontend/e2e/headers.spec.ts`). The bundled nginx log format records the full request line (`deploy/docker/nginx.conf` `log_format`). | |
| V14.3.1 | Clear authenticated data from the client when the session ends. | Met | The signed-in user is held in memory only (`frontend/lib/stores/auth.ts`) and cleared on `logout` and on any 401 (`expireSession`); browser storage holds only the theme choice (next-themes). The opt-in PWA shell never caches `/api` or credentialed requests (`ui/src/pwa/rules.ts`). No `Clear-Site-Data` header is sent. | |

## V15 Secure Coding and Architecture

| ID | Requirement | Status | Evidence on main | Open PRs |
|---|---|---|---|---|
| V15.1.1 | Document risk-based time frames for fixing vulnerable components and for routine updates. | Met | `docs/SECURITY.md` "Fixing vulnerable dependencies": critical within 7 days, high 30 days, medium 90 days, low at the next routine update; high and critical block a release (the existing CI and Trivy gates); routine updates at least monthly; what to do when no fix exists. The numbers are marked as proposed until Doug confirms them. | |
| V15.2.1 | Keep components within the documented update and fix time frames. | Partly met | `pip-audit` and `pnpm audit` run on every pull request, push and weekly, with gitleaks, Semgrep and Trivy (`.github/workflows/sec-continuous.yml`, `sec-release.yml`), and high and critical findings block the build. The time frames now exist (V15.1.1), but nothing tracks an open finding's age against them. | |
| V15.3.1 | Return only the fields a consumer needs. | Met | Routes declare Pydantic response models: `UserPublic` has no password hash, `ConnectionPublic` no credentials (`sane_core/auth/schemas.py`, `sane_core/connections/schemas.py`). Tests `tests/test_connections_router.py::test_create_github_connection_returns_public_shape`, `tests/test_auth_router.py::test_register_success_returns_user_and_sets_cookie`. Also `tests/users/test_account_routes.py::test_export_downloads_my_data_without_secrets`, `checks::test_user_responses_carry_no_secrets`. | |

## Checks a person makes

The rows no test covers: Met rows that live in the screens or the deploy,
design questions, and every Partly met, Not met and N/A row. **Sane covers**
means Sane's code or docs answer it once for every app; a person checks it
again when that code changes, and a gap is closed in Sane. **Each app must
check** means the answer depends on the app's own code, features or deploy.

| ID | Status | Who | What a person checks |
|---|---|---|---|
| V1.2.5 | N/A | Each app must check | If the app runs operating system commands, untrusted input reaches them only as separate arguments, never through a shell. |
| V1.5.1 | N/A | Each app must check | If the app parses XML, its parser refuses external entities. |
| V2.1.1 | Partly met | Sane covers | Gap: Sane's input rules are only in the code and the OpenAPI schema; write them down. |
| V3.2.1 | Met | Sane covers | The screens' headers are tested in the frontend (`frontend/test/security-headers.test.ts`, `frontend/e2e/headers.spec.ts`), not by pytest. A person re-checks them when `frontend/middleware.ts`, `frontend/next.config.ts` or `@tortu-ai/sane-ui/security` changes. An app on Sane must use `@tortu-ai/sane-ui/security` and add only the hosts it needs. |
| V3.2.2 | Met | Each app must check | The app's own screens show text through React and HTML only through `SafeHtml`; Sane's ESLint and Semgrep rules check Sane's screens. |
| V3.3.1 | Partly met | Sane covers | Gap: the cookies are `Secure` only in production and have no `__Host-` prefix. |
| V3.5.2 | N/A | Sane covers | Sane checks the origin of every unsafe request instead of relying on CORS preflight (V3.5.1). |
| V4.4.1 | N/A | Each app must check | If the app adds WebSockets, they run only over WSS. |
| V5.2.2 | Partly met | Sane covers | Gap: the picture upload checks and re-writes the contents but ignores the file's extension. |
| V5.3.1 | Met | Each app must check | `MEDIA_STORE_DIR` is outside every folder a web server serves, and the app's own uploads are never kept where a server would run or serve them. |
| V6.1.1 | Partly met | Sane covers | Gap: `docs/SECURITY.md` doesn't say the limits are per IP with no account lockout, or how credential stuffing from many addresses is handled. |
| V6.2.6 | Met | Sane covers | The password fields on the sign-in and sign-up screens and the account page's password change are `type="password"`. |
| V6.2.7 | Met | Sane covers | The password fields allow paste and set `autocomplete`, so password managers work. |
| V6.4.2 | Met | Sane covers | Sign-in has no password hints or secret questions, and an app adds none. |
| V7.2.4 | Partly met | Sane covers | Gap: signing in again doesn't end the session the browser already held (two-step completion does replace its token). |
| V8.1.1 | Partly met | Sane covers | Gap: no document lists each role's permissions; an app also writes down its own permissions and data rules. |
| V9.1.2 | Partly met | Sane covers | Gap: the OIDC ID-token check passes no algorithm list. |
| V10.4.1 to V10.4.5 | N/A | Each app must check | Only if the app becomes an OAuth authorization server: exact redirect URIs, single-use short-lived codes, minimal grants, refresh-token replay protection. |
| V11.3.1 | Partly met | Sane covers | Gap: SSO tokens are signed with RS256 (RSASSA-PKCS1-v1_5). |
| V11.3.2 | Partly met | Sane covers | Gap: Fernet (AES-128-CBC with HMAC-SHA256) is legacy in Appendix C, not approved. |
| V12.1.1 | Met | Each app must check | The live server offers only TLS 1.2 and 1.3 (the bundled nginx is set that way); check it with a TLS scanner. |
| V12.2.1 | Met | Each app must check | The live site redirects plain HTTP to HTTPS and sends HSTS. |
| V12.2.2 | Met | Each app must check | The live site's certificate is publicly trusted and renews before it expires. |
| V13.4.1 | Met | Each app must check | The deployed images and anything the web server serves hold no `.git` or other source control folder. |
| V14.2.1 | Partly met | Sane covers | Gap: magic-link and invite tokens travel in query strings, and the nginx log records full request lines. |
| V14.3.1 | Met | Sane covers | The screens keep the signed-in user in memory only and clear it on logout and on a 401; the PWA shell caches no API responses. |
| V15.1.1 | Met | Sane covers | `docs/SECURITY.md` "Fixing vulnerable dependencies" still gives the time frames Sane works to (proposed until Doug confirms them); an app that keeps other time frames writes them in its own security document. |
| V15.2.1 | Partly met | Each app must check | The app's own dependencies are audited and updated within its time frames (Sane audits its own in CI, but doesn't track a finding's age against the time frames yet). |

That is 32 rows (V10.4.1 to V10.4.5 count as five): 17 Sane covers and 15
each app must check.

The tests cover Sane's own routes and code. An app's own routes need the
app's own tests for the rows that depend on them: output encoding and queries
(V1.2.1 to V1.2.4), input validation (V2.2.1, V2.2.2), business flows
(V2.3.1), access checks (V8.2.1, V8.2.2), response fields (V15.3.1) and
file uploads (V5.2.1, V5.2.2, V5.3.1).

No row marked Met turned out not to be met when the tests were written.

## Gaps

Each Partly met row, with what would close it. Nothing here is
fixed by this checklist.

- **V2.1.1** Write down the validation rules (or publish the OpenAPI schema as
  the reference) in `docs/`.
- **V3.3.1** Rename the cookies with the `__Host-` prefix (Secure, path `/`,
  no Domain), which also needs a Secure cookie in development over https or a
  development-only fallback name.
- **V5.2.2** Check the picture's file extension against the format Pillow
  decoded (refusing a mismatch), or record that ignoring the name is
  accepted because only the re-written WebP is ever stored or served.
- **V6.1.1** Say in `docs/SECURITY.md` that limits are per IP with no account
  lockout, and how distributed credential stuffing is handled.
- **V7.2.4** End the session in the presented cookie when any sign-in method
  opens a new one.
- **V8.1.1** Add one authorization document: each role's permissions and the
  data-level rules (group scoping, owner-only connections, service keys).
- **V9.1.2** Pass an explicit algorithm list (the providers' RS256) to the ID
  token check.
- **V11.3.1** Sign SSO tokens with an approved scheme (EdDSA, ES256 or PS256)
  instead of RS256.
- **V11.3.2** Move stored secrets and the state cookie to AES-256-GCM (or
  another approved AEAD), with a re-encryption step like the existing key
  rotation.
- **V14.2.1** Move the magic-link and invite tokens to the URL fragment (or
  exchange them at once), and keep query strings out of the nginx access log.
- **V15.2.1** Track open audit findings against the V15.1.1 time frames
  (for example, a dated issue per finding that the weekly audit run checks).

## Keeping it current

Re-check a row when the code behind its evidence changes, and when the open
pull requests named above merge. Update the commit at the top when the whole
list is re-checked.
