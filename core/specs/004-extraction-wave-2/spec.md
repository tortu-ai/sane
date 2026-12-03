# Feature Specification: Extraction Wave 2 — App Registry + Theming to sane-plugins

**Feature Branch**: `004-extraction-wave-2` (work in place on `feat/extraction_wave_1`)

**Created**: 2026-07-04

**Status**: Draft

**Input**: User description: "Track C Wave 2 — extract `app/registry/` to
`sane-plugins/core/app-registry` (plugin id `app-registry`, dist
`sane-plugin-app-registry`) and `app/themes/` to `sane-plugins/core/theming`
(plugin id `theming`, dist `sane-plugin-theming`) as pip packages consumed back
by pin, mirroring Wave 1's packaging doctrine. Their tables (`registered_apps`,
`themes`) are FOUNDATIONAL: schema, migrations, and SQLAlchemy models stay in
sane-core (ADR_S0001 A-half); plugin code imports the substrate-owned models.
Release shape: sane-core 0.6.0 (BREAKING: registry/themes no longer in-tree)
+ sane-plugin-app-registry 0.1.0 + sane-plugin-theming 0.1.0 (+ Wave-1 package
re-releases for the 0.6 dependency range)."

**Governing contracts**: `sane-dev/adr/ADR_S0013_Plugin_Host.md` (pip-pinned
packaging, `sane.plugins` entry points, `[tool.sane.plugins]` pin gate, §5
lifecycle), `ADR_S0003_Socket_Pattern.md` (§5 consumer-first catalog rule;
substrate-owns-shapes), `ADR_S0004_Capability_Plugins_Target_Adapters.md`,
`ADR_S0005_Core_Companion_Plugin_Organization.md` (`sane-plugin-<id>` naming;
core = canonical default), `ADR_S0001` §1 (SemVer) + Alembic A-half —
**strategy A explicitly names the auth, theme, and registry tables as
foundational substrate schemas**. Classification baseline:
`sane-core/docs/Extraction_Inventory_v2.md` (THE scope authority for this
wave). Packaging doctrine baseline: `specs/003-extraction-wave-1/research.md`
R1–R9 — Wave 2 copies it; where this spec deviates it says so and why. Nothing
here re-decides Accepted documents; where this spec elaborates, it cites them.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Registry and theming work exactly as before, from packages (Priority: P1)

An app operator (including sane-core's own dev environment) pins
`sane-plugin-app-registry` and `sane-plugin-theming` at exact versions,
installs them, and boots. App registration, manifest fetch/validation, the
background health poller, theme CRUD, default-theme seeding, and theme
activation behave byte-for-byte as they did in v0.5.0 — **at the same URLs**
(`/api/v1/registry/*`, `/api/v1/themes/*`), with the same response shapes,
status codes, and error details, so the existing frontend pages keep working
with zero changes. The plugin listing shows both plugins `loaded` from their
own distributions. The full sane-core test suite passes with the packages
installed from the sane-plugins monorepo.

**Why this priority**: Behavior *and URL* parity under re-homed packaging is
the entire point — Wave 2 proves the doctrine works for router+service+
background-task plugins (Wave 1 proved it for socket fulfillers), which is the
shape most future plugins take.

**Independent Test**: From a sane-core checkout with the packages installed
and pinned, run the backend suite (profile `test`) — green; then follow
quickstart Scenarios 1–3 against a running instance.

**Acceptance Scenarios**:

1. **Given** both packages installed and pinned, **When** the app starts,
   **Then** `GET /api/v1/plugins` lists `app-registry` (dist
   `sane-plugin-app-registry` 0.1.0) and `theming` (dist `sane-plugin-theming`
   0.1.0) with `status.state == "loaded"`, alongside `design-agent`,
   `publish`, and `aggregate` — five plugins total.
2. **Given** a reachable Sane app at a base URL, **When** the operator POSTs
   `/api/v1/registry/register`, **Then** the manifest is fetched from
   `/.well-known/sane-manifest.json`, validated, and persisted with the same
   201/400/409 semantics and error detail text as v0.5.0.
3. **Given** registered apps and `REGISTRY_HEALTH_INTERVAL_SECONDS > 0`,
   **When** the app runs, **Then** the health poller ticks on the same
   interval, updates `status`/`last_health_ok`/`last_health_at`/`last_error`
   with identical transition semantics, and stops cleanly on shutdown — now
   owned by the plugin's lifecycle hooks instead of the substrate lifespan.
4. **Given** a fresh operator, **When** they GET `/api/v1/themes` (or
   `/themes/active`), **Then** the neutral + dark defaults are seeded exactly
   as v0.5.0, and create/update/delete/activate keep their 200/201/204/404/409
   semantics, including single-active-theme enforcement and the
   owner+name uniqueness conflict message.
5. **Given** the frontend built at v0.5.0 parity, **When** `fe-build` runs and
   the registry/themes pages are exercised, **Then** zero frontend changes are
   required (URLs, shapes unchanged).

---

### User Story 2 - Substrate without the plugins degrades visibly (Priority: P2)

An operator boots sane-core 0.6.0 **without** pinning or installing the new
packages. The app boots cleanly: registry and themes routes simply do not
exist (404), the health poller does not run, and the plugin listing shows what
is actually loaded. Crucially, the substrate's own consumers of the
foundational tables keep working: the workspace publisher/aggregator still
read existing `registered_apps` rows (the model and table are substrate-owned)
— but their health statuses go stale, which the docs call out loudly.

**Why this priority**: 0.6.0 is BREAKING precisely here; the failure mode for
apps that miss the upgrade note must be loud, attributable, and non-fatal
(Constitution: no silent failures).

**Independent Test**: quickstart Scenario 4 — boot with no Wave-2 pins; verify
listing content, 404s, engine behavior over pre-existing rows, and the
`plugin.missing` hard failure for a pin without an install.

**Acceptance Scenarios**:

1. **Given** neither Wave-2 package installed or pinned, **When** the app
   starts, **Then** startup completes, `GET /api/v1/plugins` omits
   `app-registry`/`theming`, and no poller task is spawned.
2. **Given** that state, **When** a client calls any `/api/v1/registry/*` or
   `/api/v1/themes/*` endpoint, **Then** the response is a plain 404 (route
   absent) — no 500, no partial handler.
3. **Given** pre-existing `registered_apps` rows, **When** the workspace
   publisher/aggregator run, **Then** Tier-1/2 dispatch and registered-app
   stats rows behave exactly as with the plugins installed (substrate-owned
   model), while `last_health_at` stops advancing.
4. **Given** a pin for `sane-plugin-app-registry` naming a version that is not
   installed, **When** the app starts, **Then** startup fails loudly with
   `plugin.missing` naming the distribution (existing host behavior,
   re-verified against the new dists).

---

### User Story 3 - The packages are independently testable and releasable (Priority: P3)

A plugin author works inside the sane-plugins monorepo: each package has its
own `pyproject.toml`, version, CHANGELOG, and test suite that runs green in
isolation against a path-resolved sane-core, with the registry/themes tests
ported from sane-core's suite unweakened. The workspace lock resolves all four
member packages plus sane-core in one graph; wheels build and expose their
entry points.

**Why this priority**: Wave 2 doubles the monorepo's population and is the
first test that Wave 1's harness (R4–R6 doctrine) scales without rework.

**Independent Test**: quickstart Scenario 5 — from `sane-plugins/`, run
`scripts/test.sh`; all four package suites green with ≥80% coverage each;
Scenario 6 wheel smoke.

**Acceptance Scenarios**:

1. **Given** the sane-plugins workspace, **When**
   `sane-plugin-app-registry`'s tests run standalone, **Then** the ported
   service/router/poller assertions pass (manifest fetch error taxonomy,
   CRUD ownership scoping, poller transitions and cancellation) plus new
   plugin-shape tests (id, entry point, `api_prefix == "/registry"`,
   `fulfills == []`, startup/shutdown task ownership).
2. **Given** the workspace, **When** `sane-plugin-theming`'s tests run
   standalone, **Then** the ported themes router/service assertions pass
   (default seeding idempotence, activation exclusivity, name-conflict 409)
   plus plugin-shape tests (`api_prefix == "/themes"`, `fulfills == []`).
3. **Given** either package built as a wheel, **When** it is installed into a
   fresh venv alongside sane-core, **Then** its `sane.plugins` entry point is
   discoverable and the plugin loads under a matching pin.

---

### Edge Cases

- Only one of the two packages pinned → the other's routes 404 and its rows in
  the plugin listing are absent; the loaded one is fully functional
  (per-package pins are independent — host guarantee, unchanged).
- `REGISTRY_HEALTH_INTERVAL_SECONDS=0` with the plugin installed → plugin
  loads, routes work, poller is disabled — identical to today's semantics;
  the env var names do not change even though the Settings fields move
  (research R5).
- A plugin whose `startup()` hook raises → the failure is logged and recorded
  on the plugin's status (visible in `GET /api/v1/plugins`); boot continues;
  its routes stay mounted; its `shutdown()` still runs at teardown
  (research R4 — no silent failures, no boot abort for a background-task
  failure).
- Theming installed but its routes never called → no default seeding occurs
  (seeding is first-access, unchanged); nothing in substrate startup touches
  the `themes` table.
- Alembic autogenerate run on a bare substrate (no plugins) → produces an
  empty diff: `registered_apps` and `themes` models remain imported by the
  substrate's metadata regardless of plugin presence (research R2).
- Wave-1 packages (`sane-plugin-publish`/`aggregate` 0.1.0) pinned against
  sane-core 0.6.0 → pip refuses resolution (their range caps at `<0.6`);
  Wave 2 ships 0.1.1 re-releases with a widened range (FR-011) — the
  coordinated-release order in research R10 prevents a broken window.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Two pip distributions MUST exist in the sane-plugins monorepo:
  `sane-plugin-app-registry` at `core/app-registry/` and `sane-plugin-theming`
  at `core/theming/` (ADR_S0005 §3 naming), each declaring exactly one entry
  point in the `sane.plugins` group (`app-registry`, `theming` — entry-point
  name = plugin id = directory id, per Wave 1 R1) and its own independent
  SemVer starting at 0.1.0.
- **FR-002**: `sane-plugin-app-registry` MUST contain the registry service
  (manifest fetch + validation + CRUD), the health poller, the registry router,
  and the registry pydantic schemas (`ManifestSchema`, `RegistrationRequest`,
  `RegisteredAppPublic`) — moved verbatim-plus-imports from
  `backend/app/registry/` — preserving the manifest-fetch error taxonomy,
  ownership scoping, idempotent delete, and poller transition semantics from
  v0.5.0.
- **FR-003**: `sane-plugin-theming` MUST contain the themes service, default
  theme catalog (`defaults.py`), themes router, and themes pydantic schemas —
  moved verbatim-plus-imports from `backend/app/themes/` — preserving default
  seeding (idempotent, neutral active), activation exclusivity, and the
  owner+name uniqueness semantics from v0.5.0.
- **FR-004**: The SQLAlchemy models and everything schema-shaped MUST stay in
  sane-core: `app/registry/models.py` (`RegisteredApp`, `AppStatus`,
  `AppType`) and `app/themes/models.py` (`Theme`) remain at their current
  import paths; the `registered_apps` and `themes` tables and ALL their
  migrations remain in sane-core's Alembic chain (ADR_S0001 A-half —
  strategy A names the registry and theme tables foundational). The plugins
  import these models from the substrate; no model class, table, column,
  enum, or migration moves or changes in this wave.
- **FR-005**: sane-core MUST gain a plugin **startup lifecycle hook**:
  an optional `async def startup()` on `BasePlugin` (default no-op) and a
  host-side dispatcher invoked during app lifespan startup, called in load
  order with per-plugin error isolation (a raising hook is logged, recorded
  on the plugin's status, and never aborts boot or other plugins' hooks) —
  symmetric with the existing `shutdown()` hook (ADR_S0013 §5). The registry
  health poller moves from `main.py`'s lifespan into the app-registry
  plugin's `startup()`/`shutdown()` pair; the substrate lifespan no longer
  references the poller. The poller's configuration keeps its env var names
  (`REGISTRY_HEALTH_INTERVAL_SECONDS`, `REGISTRY_HEALTH_TIMEOUT_SECONDS`)
  while the Settings fields move to plugin-local settings (research R5).
- **FR-006**: Route parity: the extracted routers MUST mount via the existing
  plugin-route mechanism (`api_router` ClassVar) with explicit `api_prefix`
  values `"/registry"` and `"/themes"` (design-agent precedent), so every
  endpoint keeps its exact v0.5.0 path, method, status codes, and response
  shape under `/api/v1`. The `registry` and `themes` mounts MUST be removed
  from `app/api/v1/router.py`. The Sane App Contract surface
  (`/.well-known/sane-manifest.json`, `/api/v1/sane/*`) MUST NOT move or
  change — verified disjoint from the plugin prefixes (research R6).
- **FR-007**: Neither plugin defines or fulfills a socket in this wave:
  `fulfills = []` for both, and the socket catalog (`core/publish`,
  `core/aggregate`) is unchanged — per ADR_S0003 §5's consumer-first rule, no
  substrate consumer dispatches into an app-registry or theming capability
  today (research R7 records the justification and the deferral triggers).
- **FR-008**: sane-core 0.6.0 MUST delete `app/registry/{service,router,
  poller,schemas}.py` and `app/themes/{service,router,schemas,defaults}.py`,
  remove the two router mounts and the poller lifespan wiring, and MUST NOT
  retain any import of the deleted modules (repo-wide grep clean; imports of
  `app.registry.models` / `app.themes.models` remain legitimate).
- **FR-009**: sane-core's dev environment MUST install both packages
  (editable, workspace-relative path sources) and pin them in
  `[tool.sane.plugins]` alongside the Wave-1 pins, so that (a) the dev server
  boots with registry + theming capability and (b) the full backend suite
  passes with behavior parity — registry/themes route coverage now exercises
  the real packaged plugins.
- **FR-010**: With the packages absent, sane-core 0.6.0 MUST boot cleanly and
  degrade per US2: registry/themes routes 404, no poller task, workspace
  engines still operate over existing `registered_apps` rows, health statuses
  visibly stale (documented), `plugin.missing` on pin-without-install.
- **FR-011**: The Wave-1 packages MUST be re-released as
  `sane-plugin-publish 0.1.1` and `sane-plugin-aggregate 0.1.1` with their
  sane-core dependency range widened to `>=0.5.0,<0.7` (no code change —
  they consume only stable plugin surface), and sane-core's pins updated;
  without this, 0.6.0 cannot resolve the Wave-1 dists (research R9).
- **FR-012**: Each plugin package MUST carry its own test suite runnable in
  isolation with ≥80% coverage (sane-plugins Constitution IV). sane-core's
  `test_registry_{service,router,poller}.py` and `test_themes_router.py`
  assertions are *relocated*, never weakened; substrate tests that need
  registered-app fixtures construct `RegisteredApp` rows directly via the
  substrate-owned model rather than importing plugin services (research R3).
- **FR-013**: Release artifacts: sane-core `CHANGELOG.md` 0.6.0 with a
  `BREAKING` section and upgrade note ("add pins + install to keep registry
  and theming; routes 404 without them; Settings fields
  `registry_health_*` moved to the plugin — env var names unchanged");
  per-plugin `CHANGELOG.md` 0.1.0 entries (+ 0.1.1 entries for the Wave-1
  packages); the `core/app-registry` and `core/theming` stub READMEs
  rewritten as shipped-package docs, superseding their pre-002
  socket-fulfiller framing (`app-registry-socket`/`theming-socket`,
  `SANE_HUB_ENABLED`) per Inventory v2 and research R7.
- **FR-014**: Zero frontend code changes: `app/(app)/registry/page.tsx`,
  `app/(app)/themes/page.tsx`, `lib/api/registry.ts`, `lib/api/themes.ts`
  stay in-tree and untouched (frontend extraction deferred to Wave 3 —
  research R8); `fe-build` runs as a regression gate only.

### Key Entities

- **Plugin distribution** — a pip package in sane-plugins
  (`sane-plugin-<id>`), one `sane.plugins` entry point, own
  version/CHANGELOG/tests (unchanged Wave-1 concept; two more instances).
- **Substrate-owned model** — a SQLAlchemy ORM class whose table is
  foundational (A-half): `RegisteredApp`, `Theme`. Lives in sane-core, is
  part of the sanctioned plugin import surface, and versions with sane-core's
  Alembic chain. **New concept this wave** — the boundary is documented in
  [data-model.md](./data-model.md).
- **Lifecycle hook pair** — `startup()`/`shutdown()` on `BasePlugin`; a
  plugin that spawns background tasks owns them across both hooks. **New
  substrate surface this wave** (additive, MINOR-shaped, shipping inside the
  0.6.0 release).
- **Route/service plugin** — a plugin whose value is routers + services (+
  optional background tasks), with `fulfills = []`; precedent: design-agent.

## Success Criteria *(mandatory)*

- **SC-001**: sane-core backend suite green (profile `test`) with the
  packages installed — zero behavioral assertions weakened; frontend build
  green (profile `fe-build`) with zero frontend diffs.
- **SC-002**: `grep -rn "app.registry.service\|app.registry.router\|app.registry.poller\|app.registry.schemas\|app.themes.service\|app.themes.router\|app.themes.schemas\|app.themes.defaults" backend/app backend/tests`
  returns nothing in sane-core at 0.6.0 (model imports excluded by
  construction).
- **SC-003**: `GET /api/v1/plugins` on a fully pinned install shows five
  plugins `loaded` (`design-agent`, `publish`, `aggregate`, `app-registry`,
  `theming`) with correct `distribution` fields; on a bare install shows
  `design-agent` only — both boots clean.
- **SC-004**: Route parity is mechanically verified: the set of
  `(method, path)` pairs under `/api/v1/registry` and `/api/v1/themes` in the
  OpenAPI schema is identical before and after the wave.
- **SC-005**: Each plugin package's standalone suite green with ≥80%
  coverage; wheels build and expose discoverable entry points in a fresh
  venv (US3.3).
- **SC-006**: Operator flows produce identical outcomes before vs after:
  register/list/get/remove app (incl. 400/409 details), poller status
  transitions, theme seed/CRUD/activate (incl. 404/409 details).
- **SC-007**: Alembic autogenerate on a bare substrate produces an empty
  diff; the migration directory is untouched by this wave.

## Assumptions

- **Wave 3 is a follow-up spec (005), out of scope here**: design-agent (into
  theming), `content/`, and the workspace split — per
  `docs/Extraction_Inventory_v2.md`. This spec moves ONLY the registry and
  themes code.
- **Frontend extraction deferred to Wave 3** (research R8): Inventory v2's W2
  frontend rows (`app/(app)/{registry,themes}/page.tsx`,
  `lib/api/{registry,themes}.ts`) are re-scoped — Wave 2 is backend-only.
  Recorded as an inventory delta; URL parity (FR-006) is what makes the
  deferral free.
- **Settings page hard split happens in Wave 3, not here** — per Doug's Q2
  ruling (sane/3). Nothing in this wave touches the Settings page or its
  panel structure.
- The `core/app-registry` and `core/theming` stub READMEs describe a pre-002
  socket-fulfiller design (`app-registry-socket`, `theming-socket`,
  hub-install gating via `SANE_HUB_ENABLED`). Superseded: both ship as
  route/service plugins without sockets (research R7); READMEs rewritten
  (FR-013). Hub-mode gating, if ever wanted, is a future call — today
  install = pin, per ADR_S0013 §5.
- `ConnectionType` and the connections module are untouched (D12 is W4+).
- The design-agent built-in stays in sane-core this wave (W3 scope); its
  theming affinity (D11/D18) is resolved by spec 005.
- No schema, no migrations, no new tables — `data-model.md` exists in this
  spec **not** because data shape changes but to pin the model-ownership
  boundary the extraction creates (the inverse of Wave 1's no-data-model
  justification).
- Distribution consumption before PyPI publication follows S0001's
  GitHub-install posture: exact-version pins with
  `git+…@<id>-vX.Y.Z#subdirectory=core/<id>` sources; sane-core's own dev
  environment uses workspace-relative editable paths (Wave 1 R6 pattern).
- Plugin ids `app-registry` and `theming` are net-new operator-visible
  identifiers (no rename this time — nothing retires); `SANE_PLUGINS_DISABLED`
  works against them out of the box.
