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

## [Unreleased]

### Added

- **`oauth-connect` plugin** (`sane_core.plugins.builtin.oauth_connect`). Google,
  Microsoft and magic-link sign-in moved out of `sane_core.auth` into a
  built-in plugin that is on by default (built-ins load without a pin; every
  app needs sign-in). `SANE_PLUGINS_DISABLED=oauth-connect` leaves password
  sign-in only, and `GET /api/v1/auth/providers` then lists password alone.
  URLs, cookies, notices, account linking and rate limits are unchanged.
- **`APP_BASE_URL`** setting: the public origin OAuth redirect URIs are built
  on. Empty means the first `ALLOWED_ORIGINS` entry.
- **Connecting outside accounts** (oauth-connect plugin). A signed-in user
  connects a Google account through `GET /api/v1/auth/connect/google/start`;
  the callback stores its refresh token in the Connections store (type
  `google-oauth`, encrypted) and returns to an app path with `connected=` or
  `connect_error=`. Same state, PKCE and config-built redirect URI as
  sign-in, and the flow is bound to the user who started it.
  `GET /api/v1/auth/connect/providers` lists what this install can connect.
  Settings: `OAUTH_CONNECT_GOOGLE_ENABLED`, `OAUTH_CONNECT_GOOGLE_CLIENT_ID` /
  `_SECRET` (falling back to the Google sign-in client) and
  `OAUTH_CONNECT_GOOGLE_SCOPES`.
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
- **OAuth redirect URIs come from configuration, not the Host header.** The
  callback URI sent to Google or Microsoft was built from the request, so a
  forged Host header could change it. It is now `APP_BASE_URL` (or the first
  `ALLOWED_ORIGINS` entry) plus the route path, the same at authorize and at
  the code exchange; the copy in the state cookie is no longer read.

### Changed

- **CI runs again.** The workflows moved from `core/.github/workflows/`, where
  GitHub never ran them, to the repo root as `core.yml`, `core-security.yml`,
  `core-release.yml` (now on `core/v*` tags) and `core-deploy.yml` (manual only
  until its droplet steps are checked against the monorepo).
- **OAuth sign-in runs on Authlib.** The state and PKCE verifier come from
  Authlib, the authorization URL from its grant-URI builder, the code
  exchange from its `AsyncOAuth2Client`, and ID-token claims are checked by
  its `CodeIDToken`, replacing the hand-written httpx code.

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
