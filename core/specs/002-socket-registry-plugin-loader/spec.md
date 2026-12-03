# Feature Specification: Socket Registry + Plugin Loader (Plugin Host)

**Feature Branch**: `002-socket-registry-plugin-loader`

**Created**: 2026-07-04

**Status**: Draft

**Input**: User description: "Backlog 1.2 — the sane-core plugin host. Implement the
discovery/mount contract locked by ADR_S0013 (pip-pinned packaging, entry-point
discovery via the `sane.plugins` group, typed socket-fulfillment Protocols, in-process
crash isolation, install/uninstall lifecycle, `GET /api/v1/plugins`), the socket
authoring contract of ADR_S0003 (v1 catalog: `core/publish` + `core/aggregate`), and
the target-descriptor manifest shape of ADR_S0004. Built-ins (Design Agent, blog
target adapters) become the first plugins registered through the same discovery path."

**Governing contracts**: `sane-dev/adr/ADR_S0013_Plugin_Host.md` (binding),
`ADR_S0003_Socket_Pattern.md`, `ADR_S0004_Capability_Plugins_Target_Adapters.md`,
`ADR_S0001` §1 (SemVer). Nothing in this spec re-decides those ADRs; where this spec
elaborates, it cites them.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Install a pinned plugin and see it running (Priority: P1)

An app operator adds a plugin to their app's pin allow-list at an exact version,
installs it, and redeploys. On startup the host discovers the plugin, loads it, and
the operator sees it — name, version, what it fulfills, and its live status — in the
app's plugin listing. A plugin package that happens to be installed on the system but
is **not** pinned never activates; a pin that names a plugin missing from the system
stops the app from starting with a loud, specific error.

**Why this priority**: This is the discovery/mount contract everything plugin-shaped
depends on (backlog 1.2: "the single most fundamental code feature"). Helm spec 005
and the `helm-plugins/` monorepo are blocked on exactly this behavior.

**Independent Test**: With only sane-core's built-ins present, boot the app and
confirm the plugin listing shows each built-in as loaded. Add a test plugin
distribution: unpinned → it is skipped and reported; pinned at the installed version
→ it loads; pinned but not installed → startup fails with a `plugin.missing` error.

**Acceptance Scenarios**:

1. **Given** a plugin package installed and pinned at its exact version, **When** the
   app starts, **Then** the plugin is discovered, registered, and appears in the
   plugin listing with status `loaded`.
2. **Given** a plugin package installed but absent from the pin allow-list, **When**
   the app starts, **Then** the plugin is not activated, is reported with status
   `skipped` (reason: not pinned), and a `plugin.skipped reason=not_pinned` log entry
   is emitted.
3. **Given** a pin naming a plugin not installed on the system, **When** the app
   starts, **Then** startup fails loudly with a `plugin.missing` error naming the
   missing plugin — no silent partial boot.
4. **Given** the same pin set booted twice, **When** the plugin listings are
   compared, **Then** the set and order of plugins are identical (deterministic load,
   sorted by plugin id).
5. **Given** a fresh sane-core instance with no external plugins, **When** the app
   starts, **Then** the built-ins (Design Agent, blog targets) load through the same
   discovery mechanism and behave exactly as before this feature.

---

### User Story 2 - A broken plugin cannot take the app down (Priority: P2)

An operator deploys with a plugin that raises during import or registration. Instead
of the app failing to start (today's behavior), the host records the failure, keeps
booting, loads every other plugin normally, and shows the broken plugin in the plugin
listing with status `failed` and a diagnostic summary. Runtime failures are equally
contained: a plugin route that blows up returns a scoped error attributed to that
plugin; a plugin's teardown hook that raises is logged and never blocks shutdown of
the app or other plugins.

**Why this priority**: ADR_S0013 names the import-time crash "the most important
defect this ADR closes." Without it, one bad plugin bricks every app that pins it.

**Independent Test**: Register a fixture plugin whose import raises. Boot: the app
serves, other plugins are loaded, and the plugin listing reports the fixture as
`failed` with an error summary. Hit a fixture plugin route that raises: the response
is a scoped 5xx naming the plugin, with no stack trace leaked and no process crash.

**Acceptance Scenarios**:

1. **Given** a plugin that raises on import or registration, **When** the app starts,
   **Then** startup completes, all other plugins load, and the broken plugin appears
   with status `failed` and a captured error summary.
2. **Given** a loaded plugin whose lazy initialization fails, **When** a request
   reaches that plugin, **Then** the response is a 503 scoped to that plugin and no
   other plugin or host route is affected.
3. **Given** a plugin HTTP route that raises an unhandled exception, **When** it is
   called, **Then** the host returns a 5xx attributed to that plugin id with a
   `{"detail": ...}` body and no stack trace in the response.
4. **Given** a plugin whose shutdown hook raises, **When** the app shuts down,
   **Then** the exception is logged, remaining plugins' shutdown hooks still run, and
   app teardown completes.

---

### User Story 3 - Publish and stats fan out through sockets (Priority: P3)

An operator publishes a post to several destinations. Behind the scenes, each
publishing destination is now a fulfiller of the `core/publish` socket and each stats
source a fulfiller of `core/aggregate` — contributed by the built-in blog-targets
plugin through its manifest rather than a hand-maintained dispatch table. The
operator-visible behavior is unchanged: one destination failing never blocks the
others, and every destination's outcome is recorded. The plugin listing shows which
targets each plugin declares (Ghost real; Substack and Medium honestly labeled as
stubs) — declared targets are not the same as enabled ones.

**Why this priority**: Sockets only exist when a real consumer is wired to them
(ADR_S0003 §5 consumer-first rule). The publisher/aggregator fan-out is the consumer
that legitimizes the v1 catalog; without this story the host has no proven plug
point.

**Independent Test**: Run the existing workspace publish and stats test scenarios
against the socket-resolved path: multi-destination publish with one failing target
records a failure for that target and success for the rest; the stats roll-up
aggregates every source with per-source error capture. Confirm the old adapter
dispatch table is gone.

**Acceptance Scenarios**:

1. **Given** connections for two publishing targets where one target's fulfiller
   raises, **When** a post is published to both, **Then** the failing target records
   a failed attempt, the healthy target records success, and the request succeeds.
2. **Given** the blog-targets built-in plugin, **When** the plugin listing is read,
   **Then** its manifest declares its targets with id, label, value proposition,
   modality, required connection types, and maturity (Ghost `real`; Substack and
   Medium `stub`).
3. **Given** a plugin declaring a target the operator has not configured a connection
   for, **When** a publish runs, **Then** that target simply does not participate —
   declared ≠ enabled.
4. **Given** the stats roll-up, **When** one source's fulfiller raises, **Then** its
   row reports the error and every other source still returns data.

---

### User Story 4 - Plugin author builds against a typed, versioned contract (Priority: P4)

A plugin author writing a fulfiller imports the socket's Protocol and data shapes,
declares in the plugin manifest which socket (and socket version) each implementation
fulfills, and runs a substrate-provided conformance helper in their own test suite.
At registration, the host structurally validates each fulfillment and checks version
compatibility; a fulfillment built against an incompatible socket version is excluded
from resolution and surfaced as a visible degradation — the plugin still loads, the
install is never bricked.

**Why this priority**: This turns "capabilities" from documentation into an enforced
contract (Constitution IV), but it only pays off once stories 1–3 give it something
to validate.

**Independent Test**: Register a fixture binding whose implementation is missing a
Protocol method → binding excluded and surfaced; a fixture binding declaring an
incompatible socket version → plugin loads, binding marked incompatible and excluded;
`assert_fulfills` in a test catches a wrong-signature implementation that the runtime
structural check cannot see.

**Acceptance Scenarios**:

1. **Given** a fulfillment whose implementation lacks a required socket method,
   **When** the plugin registers, **Then** the binding is rejected, excluded from
   resolution, and surfaced in the plugin's status; the plugin's other bindings and
   routes still work.
2. **Given** a fulfillment declaring a socket version incompatible with the host's,
   **When** the plugin registers, **Then** the plugin loads, the binding is marked
   `incompatible`, excluded from resolution, and visible in the plugin listing.
3. **Given** a conforming implementation, **When** the author runs the substrate's
   conformance helper against it, **Then** it passes; **Given** an implementation
   with a wrong method signature, **Then** the helper fails even though the runtime
   presence check would pass.
4. **Given** a second fulfiller registering for a SINGLETON socket, **When** the app
   starts, **Then** startup reports a configuration error for that socket (verified
   with a fixture socket — the v1 catalog itself contains no SINGLETON socket).

---

### User Story 5 - Opt a plugin out without uninstalling it (Priority: P5)

An operator temporarily disables a plugin — including a built-in — through app
configuration, without touching pins or redeploying a different package set. The
disabled plugin is skipped at startup, its routes are not mounted, its socket
fulfillments do not resolve, and the plugin listing reports it as skipped (disabled)
so the state is visible, not silent.

**Why this priority**: Backlog 1.2 names opt-out flags explicitly; it is an
operator-experience refinement of the lifecycle stories above.

**Independent Test**: Set the disable flag for a built-in plugin id, boot, and
confirm: status `skipped` (reason: disabled), its routes 404, its fulfillers absent
from fan-out, and removing the flag restores it fully.

**Acceptance Scenarios**:

1. **Given** a plugin id listed in the disable configuration, **When** the app
   starts, **Then** the plugin is not loaded, appears with status `skipped` (reason:
   disabled), and none of its routes or fulfillments are active.
2. **Given** the disable flag removed, **When** the app restarts, **Then** the plugin
   loads normally with no residue from the disabled period.

---

### Edge Cases

- Two different pinned plugins declare the same plugin id → the first (in
  deterministic load order) registers; the second is recorded `failed` with the
  duplicate-id error. Startup continues (the conflict is visible, not fatal).
- A plugin fulfills a socket name the host does not define → the binding is rejected
  and surfaced (unknown socket); the plugin otherwise loads.
- The pin allow-list is absent or empty → only sane-core's own built-ins load; this
  is the normal bare-substrate boot, not an error.
- A malformed pin entry (unparseable value) → hard startup error naming the entry
  (fail loudly; a typo must not silently drop a plugin).
- A disabled plugin is also the only fulfiller of a socket → resolution returns an
  empty fulfiller set (FANOUT) and the consumer degrades exactly as it does today
  with zero destinations; nothing crashes.
- A plugin's entry point loads but resolves to something that is not a plugin
  (wrong object type) → recorded `failed` with a type error summary.
- The error summary captured for a failed plugin must never include credential
  values, tokens, or secrets (Constitution III — plugins handle decrypted
  credentials).
- `clear_for_testing()`-style test resets must clear plugin registry, socket
  registry, and status records together, so test isolation holds.

## Requirements *(mandatory)*

### Functional Requirements

**Discovery, pinning & lifecycle** (ADR_S0013 §1, §2, §5)

- **FR-001**: The host MUST discover candidate plugins by enumerating the
  `sane.plugins` entry-point group at application startup, and this MUST be the only
  registration path — built-ins and external plugins share it (no parallel in-tree
  import path remains).
- **FR-002**: The host MUST load an externally packaged plugin only when its
  distribution name and exact version appear in the consuming app's pin allow-list
  (`[tool.sane.plugins]` in `pyproject.toml`); plugins shipped by sane-core's own
  distribution are implicitly allowed.
- **FR-003**: An entry point present on the system but not pinned MUST be skipped,
  recorded with status `skipped` (reason `not_pinned`), and logged as
  `plugin.skipped reason=not_pinned` — installed-but-unpinned is never silently
  active.
- **FR-004**: A pin naming a plugin not found on the system MUST abort startup with a
  `plugin.missing` error naming the plugin (fail loudly, no silent failures).
- **FR-005**: Loading MUST be deterministic: the same pin set MUST produce the same
  load order (sorted by plugin id) and the same registry contents on every boot. The
  loader runs once, at startup.
- **FR-006**: Registration MUST continue to flow through the existing plugin registry
  (`register()`, duplicate ids raise); only the feed into it changes. A duplicate-id
  conflict MUST be captured per-plugin (later plugin recorded `failed`) rather than
  aborting startup, and MUST be visible in the status surface and logs.
- **FR-007**: The runtime lifecycle MUST be `discover → load → register → (lazy)
  initialize → shutdown`. Plugins MAY implement an optional async shutdown hook
  (default no-op) that the host calls on app teardown; existing plugins are
  unaffected.
- **FR-008**: Install MUST be a deploy-time operation (add pin at exact version,
  install, redeploy) and uninstall its reverse (remove pin, redeploy). Runtime
  hot-install/uninstall is explicitly out of scope for v1.
- **FR-009**: The operator MUST be able to disable any plugin — including built-ins —
  by id through app configuration without uninstalling it. A disabled plugin is
  recorded `skipped` (reason `disabled`); its routes are not mounted and its socket
  fulfillments do not resolve.

**Crash isolation** (ADR_S0013 §4)

- **FR-010**: A plugin that raises during entry-point load or registration MUST NOT
  prevent host startup or the loading of other plugins; the failure MUST be recorded
  with status `failed` and a captured error summary.
- **FR-011**: A plugin whose lazy initialization fails MUST surface a 503 scoped to
  that plugin's own routes/socket calls; the host and other plugins are unaffected
  (existing behavior, preserved).
- **FR-012**: FANOUT socket dispatch MUST run each fulfiller inside an error
  boundary: one fulfiller raising is captured as a per-fulfiller error in the
  aggregated result while the remaining fulfillers still run.
- **FR-013**: An unhandled exception in a plugin-owned HTTP route MUST be caught by
  the host and returned as a scoped 5xx attributed to that plugin id, using the
  standard `{"detail": ...}` error shape with no stack trace leaked.
- **FR-014**: A plugin shutdown hook that raises MUST be logged and MUST NOT block
  app teardown or other plugins' shutdown hooks.
- **FR-015**: Captured error summaries (load tracebacks, route failures) MUST never
  contain secrets, tokens, passwords, or decrypted credential values.
- **FR-016**: The v1 isolation boundary is in-process error isolation only — not a
  resource or security sandbox — and this limit MUST be documented in
  `docs/SECURITY.md` under Deploy-Time Decisions.

**Sockets** (ADR_S0003; ADR_S0013 §3)

- **FR-017**: The host MUST define sockets as namespaced (`core/<noun>`), versioned,
  runtime-checkable Protocol contracts with a declared cardinality (`SINGLETON` |
  `FANOUT`), each socket in its own substrate-owned module together with its data
  shapes and a registrable `SocketSpec` descriptor.
- **FR-018**: The v1 socket catalog MUST be exactly two sockets, both FANOUT:
  `core/publish` (`PublishTarget.publish(payload) -> PublishResult`) and
  `core/aggregate` (`StatsSource.get_stats() -> PlatformStats`). No other socket
  ships in this feature.
- **FR-019**: Socket data shapes MUST be field-compatible with today's shapes
  (`SaneContent` → `PublishPayload`; existing `PublishResult` and `PlatformStats`)
  so the backlog-1.3 extraction is a rename, not a redesign. Superset discipline:
  fields are only ever added optional-with-default.
- **FR-020**: The plugin manifest MUST gain `fulfills` (a list of socket bindings:
  socket name, the socket version the implementation was built against, and the
  implementation/factory). `capabilities` MUST be retained as a deprecated free-text
  label through 0.x (removed at 1.0 per ADR_S0013 §3).
- **FR-021**: At registration the host MUST structurally validate each binding's
  implementation against the socket's Protocol and check socket-version
  compatibility. A binding that fails either check MUST be excluded from resolution
  and surfaced in the plugin's status; the plugin itself still loads (visible
  degradation, never a bricked install).
- **FR-022**: The host MUST expose exactly one resolution seam: `resolve(spec)`
  (compatible fulfillers, deterministic order sorted by plugin id; the single
  fulfiller for SINGLETON, with the substrate default returned when no plugin
  overrides) and `dispatch_fanout(spec, call)` (per-fulfiller error-boundary
  execution with aggregated outcomes). Consumers never import plugin code.
- **FR-023**: A second compatible fulfiller registering for a SINGLETON socket MUST
  be a startup error. (Enforced by machinery and tested via fixture; the v1 catalog
  has no SINGLETON socket.)
- **FR-024**: The workspace publisher and stats aggregator MUST obtain their
  platform-target fulfillers through `core/publish` / `core/aggregate` resolution
  instead of the hand-maintained adapter dispatch table, while preserving their
  observable behavior: parallel fan-out, per-destination outcome rows
  (`PublicationAttempt`), per-source stats rows, and one failure never blocking the
  rest. (The Tier 1/2 registered-app HTTP branch of both consumers is not
  socket-mediated in v1 — see Assumptions.)

**Targets** (ADR_S0004 §3)

- **FR-025**: The plugin manifest MUST gain `targets` — one descriptor per concrete
  target the plugin ships, carrying: stable id, label, value-proposition one-liner,
  modality (`local` | `cloud` | `na`), required connection types, and maturity
  (`real` | `stub` | `planned`).
- **FR-026**: Declared ≠ enabled: the manifest lists every shipped target (stubs
  honestly labeled); which targets participate at runtime is app configuration, not
  a pin — in v1, a target is enabled iff the operator has configured a matching
  connection.
- **FR-027**: For FANOUT sockets a plugin contributes one fulfiller per enabled
  target; for SINGLETON sockets a plugin fulfills the socket once and routes to its
  configured target internally.

**Manifest exposure & API** (ADR_S0013 §5; ADR_S0004 §3)

- **FR-028**: `GET /api/v1/plugins` MUST extend its current response additively with:
  `fulfills` (resolved socket bindings + per-binding compatibility state), `targets`,
  and a `status` object (`state ∈ {loaded, failed, skipped, incompatible}` plus
  `error` and, for skipped, a `reason`). Failed and skipped plugins MUST appear in
  the listing. All existing fields are unchanged (additive = sane-core MINOR per
  ADR_S0001 §1).
- **FR-029**: Built-ins (Design Agent and the blog target adapters as an in-tree
  capability plugin) MUST be exposed through the same entry-point mechanism from
  sane-core's own distribution, register through the loader, and behave exactly as
  before (same endpoints, same manifest identity).

**Author tooling & migration**

- **FR-030**: The substrate MUST export a conformance test helper —
  `assert_fulfills(impl, spec)` — that exercises signature-level compatibility
  beyond the runtime presence check, for plugin authors to run in their own suites.
- **FR-031**: The migration from the current builtin registry MUST leave the
  existing plugin/registry/publisher/aggregator behavior intact: existing tests keep
  passing (modulo mechanical updates for the new dispatch path), and the test-reset
  seam clears plugin registry, socket registry, and statuses together.

### Key Entities

- **SocketSpec**: A host-owned extension-point descriptor — namespaced name,
  independent SemVer, cardinality, and the Protocol contract fulfillers must satisfy.
- **Socket data shapes**: The Protocol's input/output types, owned by the socket
  module (`PublishPayload`, `PublishResult`, `PlatformStats`).
- **SocketBinding**: A plugin's declaration that it fulfills a socket — socket name,
  socket version built against, implementation, optional owning target id; carries a
  computed compatibility state after registration.
- **TargetDescriptor**: A concrete destination/provider a capability plugin ships —
  id, label, value prop, modality, connection types, maturity.
- **PluginManifest** (extended): existing identity fields + `fulfills`, `targets`,
  deprecated `capabilities`.
- **PluginStatus**: The host's record of one discovered plugin's fate — state
  (`loaded` | `failed` | `skipped` | `incompatible`), error summary, skip reason.
- **Pin allow-list**: The consuming app's `[tool.sane.plugins]` table — the explicit
  set of external plugin name→version pins the loader honors.
- **Fulfiller outcome**: Per-fulfiller result of a FANOUT dispatch — success value or
  captured error, attributed to plugin id and target id.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A plugin raising on import no longer aborts startup: the app serves
  requests and the plugin listing reports the failure with a diagnostic — today the
  same defect kills the boot (0% availability → 100% for unaffected surface).
- **SC-002**: Zero silent plugin states: 100% of discovered entry points are
  accounted for in the plugin listing as loaded, failed, skipped, or incompatible,
  each with a matching structured log line.
- **SC-003**: Determinism: two boots with the same pin set produce identical plugin
  listings (same members, same order), verified in tests.
- **SC-004**: Behavior parity for the fan-out consumers: the pre-existing workspace
  publish and stats scenarios (multi-destination, one failing target, outcome rows)
  pass against the socket-resolved path with unchanged operator-visible results.
- **SC-005**: Single loader path: after migration, removing the socket/loader
  machinery's entry points is the only way to stop a built-in from loading — no
  import side-effect registration remains anywhere in the tree.
- **SC-006**: An operator can disable any plugin with one configuration change and
  observe status `skipped` in the API, with no code changes and no uninstall.
- **SC-007**: The conformance helper catches a wrong-signature fulfiller that the
  runtime structural check accepts, demonstrated by a test.
- **SC-008**: Quality floor: ≥80% coverage on all new/modified plugin-host modules;
  the full backend suite is green; plugin discovery adds no perceptible startup cost
  at portfolio scale (~10 plugins, < 100 ms budget).

## Assumptions

- **Trust model (v1)**: plugins are version-pinned, first-party-or-vetted packages
  (ADR_S0013 §1); in-process error isolation is therefore sufficient and
  process/sandbox isolation is deferred to a future ADR.
- **Extraction is out of scope**: moving the blog adapters / publisher / aggregator
  into `sane-plugins` is backlog 1.3. This feature makes the built-ins the first
  in-tree fulfillers via the same discovery path; no code leaves the repo.
- **Catalog freeze**: exactly `core/publish` and `core/aggregate` ship here.
  `core/llm-provider`, `core/theme-source`, and the Datamine sockets land with their
  own spec cycles (ADR_S0003 §5).
- **Tier 1/2 registered-app destinations** (satellite HTTP push/pull in publisher and
  aggregator) remain consumer-internal in v1 — they are Sane App Contract calls, not
  socket fulfillers. Only the Tier 3 platform-adapter branch moves behind sockets.
- **Rendering is Helm's job**: this feature ships the manifest/status/targets data on
  `GET /api/v1/plugins`; sidebar entries, status badges, and target pickers are Helm
  spec 005 (Constitution Principle I).
- **Enabled-target state** lives in app configuration (v1: the presence of a matching
  Connection), unversioned, per ADR_S0004 §3.
- **sane-core is installed as a distribution** in its own venv (uv-managed editable
  install), so its own entry points are enumerable — the standard dev and Docker
  setup already satisfies this.
- **`capabilities` and `required_connections`** stay on the manifest unchanged
  (deprecated / overlap noted) through 0.x; their removal/consolidation is the 1.0
  cleanup (ADR_S0013 §3, ADR_S0004 Consequences).
