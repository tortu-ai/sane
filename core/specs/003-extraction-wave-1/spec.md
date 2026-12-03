# Feature Specification: Extraction Wave 1 — Blog Target Fulfillers to sane-plugins

**Feature Branch**: `003-extraction-wave-1`

**Created**: 2026-07-04

**Status**: Draft

**Input**: User description: "Track C Wave 1 — extract the `blog-targets` builtin
(publisher fulfillers / target adapters) to `sane-plugins/core/publish` and the
aggregator fulfiller side to `sane-plugins/core/aggregate`, as real pip packages
with `sane.plugins` entry points, installed back into sane-core's dev environment
so the suite still passes. sane-core keeps the sockets, the dispatch engines
(consumers), and the Sane App Contract routes. Release shape: sane-core 0.5.0
(BREAKING: blog built-ins no longer in-tree; apps add pins) + the first
sane-plugins package releases."

**Governing contracts**: `sane-dev/adr/ADR_S0013_Plugin_Host.md` (binding —
pip-pinned packaging, `sane.plugins` entry points, `[tool.sane.plugins]` pin gate),
`ADR_S0003_Socket_Pattern.md`, `ADR_S0004_Capability_Plugins_Target_Adapters.md`,
`ADR_S0005_Core_Companion_Plugin_Organization.md` (`sane-plugin-<id>` distribution
naming; core = canonical default fulfiller), `ADR_S0001` §1 (SemVer) + Alembic
A-half (foundational tables stay in sane-core's chain). Classification baseline:
`sane-core/docs/Extraction_Inventory_v2.md`. Nothing here re-decides those
documents; where this spec elaborates, it cites them.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Publishing works exactly as before, from packages (Priority: P1)

An app operator (including sane-core's own dev environment) pins
`sane-plugin-publish` and `sane-plugin-aggregate` at exact versions, installs them,
and boots. Ghost publishing and the stats roll-up behave byte-for-byte as they did
in v0.4.0: the plugin listing shows the publish and aggregate fulfillers as
`loaded`, publishing to Ghost records a success `PublicationAttempt`, a stub target
(Substack/Medium) records its failure row without blocking Ghost, and non-platform
connection types record SKIPPED. The full sane-core test suite passes with the
packages installed from the sane-plugins monorepo.

**Why this priority**: Behavior parity under re-homed packaging is the entire point
of Wave 1 — it proves the plugin host's pip-pinned consumption story end to end
with real out-of-tree packages, which every later wave repeats.

**Independent Test**: From a sane-core checkout with the sane-plugins packages
installed and pinned, run the backend suite (profile `test`) — green; then follow
quickstart Scenario 1 against a running instance.

**Acceptance Scenarios**:

1. **Given** `sane-plugin-publish` and `sane-plugin-aggregate` installed and pinned
   at their exact versions, **When** the app starts, **Then** `GET /api/v1/plugins`
   lists both plugins with `status.state == "loaded"`, their distributions named
   (`sane-plugin-publish`, `sane-plugin-aggregate` — no longer `sane-core`), the
   publish plugin exposing three targets (Ghost `real`, Substack/Medium `stub`)
   with three `core/publish` bindings, and the aggregate plugin exposing three
   `core/aggregate` bindings.
2. **Given** a configured Ghost connection, **When** the operator publishes a post
   to it, **Then** a `PublicationAttempt` succeeds with the same external id/url
   semantics as v0.4.0.
3. **Given** a publish to Ghost + Substack together, **When** it runs, **Then** the
   Substack stub records its failure row and Ghost still succeeds (one target never
   blocks another — FANOUT boundary unchanged).
4. **Given** a non-publishing connection type (e.g. github-pat) selected as a
   destination, **When** the operator publishes, **Then** a SKIPPED attempt row is
   recorded with the same detail text behavior as v0.4.0.
5. **Given** the stats roll-up, **When** it runs, **Then** per-source rows appear
   for platform connections through the aggregate fulfillers, and registered-app
   rows are unchanged.

---

### User Story 2 - Substrate without the plugins degrades visibly (Priority: P2)

An operator boots sane-core 0.5.0 **without** pinning or installing the new
packages. The app boots cleanly (blog publishing is no longer a built-in
capability): the plugin listing shows only the remaining built-in (design-agent),
and an attempted publish to a platform connection records a SKIPPED/failed attempt
that names the missing capability — no crash, no silent success.

**Why this priority**: 0.5.0 is BREAKING precisely here; the failure mode for apps
that miss the upgrade note must be loud, attributable, and non-fatal (Constitution:
no silent failures).

**Independent Test**: quickstart Scenario 3 — boot with no `[tool.sane.plugins]`
entries; verify listing content and publish outcome rows.

**Acceptance Scenarios**:

1. **Given** no blog plugins installed or pinned, **When** the app starts, **Then**
   startup completes, `GET /api/v1/plugins` shows `design-agent` only, and no
   `core/publish`/`core/aggregate` bindings resolve.
2. **Given** that state, **When** the operator publishes to a Ghost connection,
   **Then** the attempt records SKIPPED with a detail explaining no publishing
   fulfiller is bound for that connection type — the request returns normally.
3. **Given** that state, **When** the stats roll-up runs over a platform
   connection, **Then** its row carries the not-a-publishing-platform/no-fulfiller
   detail and other sources still report.
4. **Given** a pin for `sane-plugin-publish` naming a version that is not
   installed, **When** the app starts, **Then** startup fails loudly with
   `plugin.missing` (existing host behavior, re-verified against the new dists).

---

### User Story 3 - The packages are independently testable and releasable (Priority: P3)

A plugin author works inside the sane-plugins monorepo: each package has its own
`pyproject.toml`, version, CHANGELOG, and test suite that runs green in isolation
(against a pinned/path-resolved sane-core), using the substrate's published
conformance helper (`assert_fulfills`) to prove socket conformance. The monorepo's
uv workspace resolves both packages plus their sane-core dependency in one lock.

**Why this priority**: This is the template every later plugin (waves 2–3, and all
15 stubs) will copy; getting the harness boring and repeatable now is what makes
the rest of Track C mechanical.

**Independent Test**: quickstart Scenario 4 — from `sane-plugins/`, run each
package's pytest suite standalone; both green with ≥80% coverage per plugin.

**Acceptance Scenarios**:

1. **Given** the sane-plugins workspace, **When** `sane-plugin-publish`'s tests run
   standalone, **Then** the adapter behavior tests (ported from sane-core's
   `test_workspace_adapters.py`) pass, and `assert_fulfills` proves every adapter
   against BOTH `PUBLISH` and `AGGREGATE` socket specs.
2. **Given** the workspace, **When** `sane-plugin-aggregate`'s tests run
   standalone, **Then** its plugin class exposes exactly three `core/aggregate`
   bindings and conformance passes.
3. **Given** either package built as a wheel, **When** it is installed into a fresh
   venv alongside sane-core, **Then** its `sane.plugins` entry point is
   discoverable and the plugin loads under a matching pin.

---

### Edge Cases

- Both packages installed but only `sane-plugin-publish` pinned → publish works;
  aggregate fulfillers are `skipped/not_pinned`; stats rows degrade per US2.3.
  (Per-package pins are independent — the host already guarantees this.)
- `sane-plugin-aggregate` pinned without `sane-plugin-publish` installed → pip
  refuses (aggregate declares publish as a dependency); if force-installed
  broken, the host records the plugin `failed` with a secret-free summary and boots.
- Version skew: plugin built against socket `1.0.0` keeps loading across sane-core
  0.5.x (caret compatibility, host behavior unchanged — re-verified from external
  dists).
- Duplicate plugin id (old in-tree `blog-targets` vs new packages) cannot occur:
  0.5.0 deletes the in-tree plugin and its entry point in the same release that
  the packages first ship.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Two pip distributions MUST exist in the sane-plugins monorepo:
  `sane-plugin-publish` at `core/publish/` and `sane-plugin-aggregate` at
  `core/aggregate/` (ADR_S0005 §3 naming), each declaring exactly one entry point
  in the `sane.plugins` group and its own independent SemVer starting at 0.1.0.
- **FR-002**: `sane-plugin-publish` MUST contain the Ghost/Substack/Medium platform
  adapters (moved verbatim-plus-imports from `backend/app/workspace/adapters/`),
  the three `TargetDescriptor`s, and three `core/publish` socket bindings —
  preserving target ids (`ghost`, `substack`, `medium`), maturity labels, and
  connection-type mappings from v0.4.0's `blog-targets`.
- **FR-003**: `sane-plugin-aggregate` MUST bind the same three adapters to
  `core/aggregate` (three bindings), consuming the adapter classes from
  `sane-plugin-publish` as an ordinary pip dependency — the adapter code exists in
  exactly one place.
- **FR-004**: Both packages MUST depend on `sane-core` as a normal pip requirement
  (compatible range `>=0.5.0,<0.6`) and import only its public plugin surface
  (`app.plugins.base`, `app.plugins.sockets.*`, `app.connections.models`
  ConnectionType) — no substrate-internal reach-ins (sane-plugins Constitution I).
- **FR-005**: sane-core 0.5.0 MUST delete `app/plugins/builtin/blog_targets.py`,
  the whole `app/workspace/adapters/` package, the `blog-targets` entry point from
  `backend/pyproject.toml`, and `tests/test_workspace_adapters.py` — and MUST NOT
  retain any import of the deleted modules (repo-wide grep clean).
- **FR-006**: sane-core's dev environment MUST install both packages (editable,
  workspace-relative path sources) and pin them in a `[tool.sane.plugins]` table so
  that (a) the dev server boots with publishing capability and (b) the full backend
  suite passes unmodified in behavior — publisher/aggregator/router tests exercise
  the real packaged fulfillers.
- **FR-007**: With the packages absent, sane-core 0.5.0 MUST boot cleanly and
  degrade per US2 (SKIPPED/no-fulfiller rows; no startup error unless a pin names
  an uninstalled distribution).
- **FR-008**: The sockets (`core/publish`, `core/aggregate`), their payload/result
  shapes, the dispatch engines (`workspace/publisher.py`, `aggregator.py`),
  `PublicationAttempt` + its migration, and the Sane App Contract routes MUST NOT
  move or change signature in this wave (socket signatures are MAJOR surface,
  ADR_S0001 §1; Alembic A-half — no schema changes at all).
- **FR-009**: Each plugin package MUST carry its own test suite runnable in
  isolation with ≥80% coverage (sane-plugins Constitution IV), using
  `app.plugins.sockets.testing.assert_fulfills` for conformance; the shared harness
  pattern (fixtures, uv invocation) MUST be documented so waves 2–3 copy it.
- **FR-010**: Release artifacts: sane-core `CHANGELOG.md` 0.5.0 with a `BREAKING`
  section and an upgrade note ("add pins + install to keep blog publishing");
  per-plugin `CHANGELOG.md` 0.1.0 entries; the two stub READMEs at
  `sane-plugins/core/{publish,aggregate}/` rewritten to describe the shipped
  fulfiller packages (superseding their pre-002 engine framing, per Inventory v2).
- **FR-011**: Operator-visible identity: the plugin listing MUST attribute each
  plugin to its real distribution and version; `SANE_PLUGINS_DISABLED` MUST work
  against the new plugin ids; the id change from `blog-targets` is called out in
  the 0.5.0 upgrade note.

### Key Entities

- **Plugin distribution** — a pip package in sane-plugins (`sane-plugin-<id>`),
  carrying one `sane.plugins` entry point, its own version/CHANGELOG/tests.
- **Target adapter** — Ghost/Substack/Medium classes implementing both socket
  Protocols; owned by `sane-plugin-publish`, shared into `sane-plugin-aggregate`.
- **Socket binding** — unchanged host concept; six total across the two packages
  (3 publish + 3 aggregate).
- **PublicationAttempt** — unchanged substrate ORM row; the parity oracle for US1.

## Success Criteria *(mandatory)*

- **SC-001**: sane-core backend suite green (profile `test`) with the packages
  installed — zero behavioral assertions weakened; frontend build green (profile
  `fe-build`) with zero frontend changes required.
- **SC-002**: `grep -rn "workspace.adapters\|blog_targets" backend/app backend/tests`
  returns nothing in sane-core at 0.5.0.
- **SC-003**: `GET /api/v1/plugins` on a pinned install shows the two plugins
  `loaded` with `distribution` fields naming the sane-plugin dists; on a bare
  install shows `design-agent` only — both boots clean.
- **SC-004**: Each plugin package's standalone suite green with ≥80% coverage;
  `assert_fulfills` passes for all three adapters against both sockets.
- **SC-005**: A wheel build of each package installs into a fresh venv and its
  entry point is discoverable (US3.3) — proving consumption does not depend on the
  monorepo checkout.
- **SC-006**: Publish/stats operator flows produce identical outcome rows
  (success/failed/SKIPPED semantics and detail text) before vs after the wave.

## Assumptions

- **Waves 2 and 3 are follow-up specs, out of scope here.** Wave 2 (spec 004):
  `app/registry/` → `core/app-registry` and `app/themes/` → `core/theming`.
  Wave 3 (spec 005): design-agent (into theming), content, and workspace split.
  Scope for both is classified in `docs/Extraction_Inventory_v2.md` — this spec
  moves ONLY the blog target fulfiller side.
- The sane-plugins stub READMEs for `core/publish`/`core/aggregate` described the
  pre-002 plan (engines extract). Superseded: engines stay in sane-core as socket
  consumers (Inventory v2 delta 1); this spec re-purposes those directories for
  the fulfiller packages and rewrites the READMEs (FR-010).
- `ConnectionType` stays intact in substrate through this wave (D12 capability
  split is W4+); the adapters keep importing it from `app.connections.models`.
- No schema, no migrations, no frontend code changes — `fe-build` runs as a
  regression gate only. Hence no `data-model.md` in this spec (plan.md records the
  justification).
- Distribution consumption before PyPI publication follows S0001's GitHub-install
  posture: exact-version pins with `git+…@<tag>` install sources; sane-core's own
  dev environment uses workspace-relative editable paths.
- The plugin ids become `publish` and `aggregate` (entry-point name = plugin id =
  `core/<id>` directory); the `blog-targets` id retires at 0.5.0 (FR-011).
  Flagged to HPO in research R2 before implementation.
