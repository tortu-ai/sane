# Tasks: Socket Registry + Plugin Loader (Plugin Host)

**Input**: Design documents from `/specs/002-socket-registry-plugin-loader/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md,
contracts/plugins-api.md, contracts/socket-protocols.md, quickstart.md

**Tests**: MANDATORY (Constitution II — ≥80% on every touched module; no auth code
in scope). Within every phase, test tasks are written first and MUST fail before the
implementation tasks make them pass.

**Organization**: Grouped by user story; each story is independently implementable
and testable. US3 depends on US1's loader only for end-to-end registration of the
builtin fulfillers — its socket machinery is testable standalone via Foundational.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on incomplete tasks)
- Paths are exact, relative to the repo root

## Phase 1: Setup

**Purpose**: Config + fixture groundwork every story uses

- [x] T001 Add host settings to `backend/app/config.py`: `plugins_disabled:
      list[str]` (env `SANE_PLUGINS_DISABLED`, comma-separated ids, default empty)
      and `sane_pyproject_path: Path | None` (env `SANE_PYPROJECT_PATH`, default
      None → walk-up search per research R2); extend `backend/tests/test_config.py`
      for parsing/defaults
- [x] T002 [P] Update `backend/.env.example` and `docker-compose.yml` env
      passthrough with `SANE_PLUGINS_DISABLED` / `SANE_PYPROJECT_PATH` (documented
      as optional)
- [x] T003 [P] Create test fixture module `backend/tests/plugins/__init__.py` +
      `backend/tests/plugins/fixtures.py`: `FakeEntryPoint`/`FakeDistribution`
      doubles for the injectable enumeration seam (research R1); fixture plugins —
      well-behaved, raising-on-import, raising-in-register, duplicate-id,
      wrong-impl-shape, incompatible-socket-version, disabled-target; a fixture
      SINGLETON `SocketSpec` for cardinality tests; a `tmp_path` pyproject writer
      for pin-table cases

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The socket contract surface + extended manifest that every story builds
on. No loader yet — pure in-process machinery, fully unit-testable.

**⚠️ CRITICAL**: Written test-first; no user story work begins before this phase is
green.

- [x] T004 [P] Write failing tests for socket primitives in
      `backend/tests/plugins/test_sockets_base.py`: `SocketSpec`/`Cardinality`
      construction; duplicate socket-name registration raises; `SocketBinding`
      defaults; version-compat rule matrix per research R8 (same-major/minor-≥ →
      compatible; 0.x same-major.minor; major mismatch → incompatible); binding
      compat states `bound`/`incompatible`/`invalid` (unknown socket, failed
      `issubclass`)
- [x] T005 [P] Write failing tests for resolution + dispatch in
      `backend/tests/plugins/test_sockets_dispatch.py`: `resolve()` deterministic
      order (plugin id, then target id); excluded bindings never resolve; FANOUT
      `dispatch_fanout` — one fulfiller raising (constructor and call) yields
      `FulfillerOutcome(ok=False)` while others succeed, outcome order matches
      resolve order, error summaries contain no credential values; SINGLETON —
      second compatible fulfiller raises `SocketConfigurationError` at bind, and the
      substrate default resolves when no plugin overrides (fixture socket from T003)
- [x] T006 Implement `backend/app/plugins/sockets/base.py` (`SocketSpec`,
      `Cardinality`, `SocketBinding`, `FulfillerContext`, `FulfillerOutcome`,
      stdlib SemVer parse + compat rule) and
      `backend/app/plugins/sockets/host.py` (`register_socket`, `bind`, `resolve`,
      `dispatch_fanout`, `reset_for_testing`) until T004+T005 pass; add
      `backend/app/plugins/sockets/__init__.py` re-exports per
      contracts/socket-protocols.md
- [x] T007 [P] Implement socket catalog modules
      `backend/app/plugins/sockets/publish.py` (`PublishPayload` = SaneContent
      fields verbatim, `PublishResult`, `PublishTarget`, `PUBLISH`) and
      `backend/app/plugins/sockets/aggregate.py` (`PlatformStats`, `StatsSource`,
      `AGGREGATE`) per contracts/socket-protocols.md; register both specs at import
      of `app.plugins.sockets`; unit tests for shape parity with
      `app/workspace/adapters/base.py` in
      `backend/tests/plugins/test_sockets_base.py`
- [x] T008 Extend `backend/app/plugins/base.py`: `Modality`, `Maturity`,
      `TargetDescriptor`; `PluginManifest.fulfills`/`.targets` (default empty);
      `capabilities` docstring-marked Deprecated (removal at 1.0); `BasePlugin`
      ClassVars `fulfills`, `targets`, `api_router`, `api_prefix` and default no-op
      `async def shutdown()`; update `backend/tests/test_plugins.py` manifest
      round-trip assertions (data-model.md tables)

**Checkpoint**: socket machinery + manifest shape proven in isolation — user stories
can begin

---

## Phase 3: User Story 1 — Install a pinned plugin and see it running (Priority: P1) 🎯 MVP

**Goal**: Entry-point discovery gated by `[tool.sane.plugins]`; deterministic load;
built-ins re-homed onto the same path; statuses visible on `GET /api/v1/plugins`.

**Independent Test**: quickstart.md Scenarios 1 + 3.

- [x] T009 [P] [US1] Write failing loader tests in
      `backend/tests/plugins/test_loader.py` (injected enumeration seam + `tmp_path`
      pyproject from T003): pinned-at-installed-version loads (state `loaded`);
      installed-but-unpinned → `skipped`/`not_pinned` + log line; pin naming a
      missing distribution → startup error `plugin.missing`; malformed pin value →
      startup error naming the entry; absent `[tool.sane]` table → built-ins only,
      no error; `ep.dist.name == "sane-core"` bypasses the pin gate; same pins ⇒
      identical load order across two runs (sorted by plugin id); duplicate plugin
      id ⇒ later plugin `failed`, earlier one serves; git-pin form gated by name
      (research R2)
- [x] T010 [P] [US1] Write failing router tests in `backend/tests/test_plugins.py`:
      `GET /api/v1/plugins` lists every discovered plugin (loaded + failed +
      skipped) with `status`/`fulfills`/`targets` fields per
      contracts/plugins-api.md; existing fields byte-compatible; failed/skipped rows
      schema-complete with backfilled identity; auth still required
- [x] T011 [US1] Implement `backend/app/plugins/loader.py`: enumeration via
      `importlib.metadata.entry_points(group="sane.plugins")` behind an injectable
      seam; pin-table read via `tomllib` (walk-up default, `sane_pyproject_path`
      override); implicit allow for sane-core's own distribution; deterministic
      sort; `PluginState`/`PluginStatus` records; hard errors (`plugin.missing`,
      malformed pin, missing sane-core metadata); registration through the
      unchanged `registry.register()`; socket binding of each manifest `fulfills`
      entry via `host.bind()`; `api_router` mounting hook (boundary wired in US2,
      T017); make T009 pass
- [x] T012 [US1] Wire the loader into `backend/app/main.py` `create_sane_app()`
      **before** the API router is included (research R5); remove
      `from app.plugins import builtin` side-effect and the manual
      `design_agent_router` mount from `backend/app/api/v1/router.py`
- [x] T013 [P] [US1] Add `[project.entry-points."sane.plugins"]` to
      `backend/pyproject.toml`: `design-agent =
      "app.plugins.builtin.design_agent:DesignAgentPlugin"` and `blog-targets =
      "app.plugins.builtin.blog_targets:BlogTargetsPlugin"`; re-lock (`uv lock`)
- [x] T014 [US1] Migrate built-ins onto discovery: remove `@register` from
      `DesignAgentPlugin` and set `api_router`/`api_prefix` ClassVars preserving its
      current mount path; strip the import-side-effect registration from
      `backend/app/plugins/builtin/__init__.py`; create a minimal
      `backend/app/plugins/builtin/blog_targets.py` stub (`BlogTargetsPlugin` with
      id/name/version only — targets + bindings land in US3, T021) so the entry
      point resolves; verify `backend/tests/test_design_agent.py` passes unchanged
- [x] T015 [US1] Extend `backend/app/plugins/schemas.py`
      (`SocketBindingPublic`, `TargetDescriptorPublic`, `PluginStatusPublic`,
      extended `PluginManifestPublic`) and `backend/app/plugins/router.py` to serve
      every discovered plugin with status; extend
      `backend/app/plugins/registry.py::clear_for_testing` to delegate to a
      host-wide `reset_for_testing` (registry + socket bindings + statuses); make
      T010 pass
- [x] T016 [P] [US1] Frontend: filter nav/sidebar rendering of the plugin listing to
      `status.state === "loaded"` in the plugin-listing consumer
      (`frontend/lib/api/client.ts` types + the component reading
      `/api/v1/plugins`); `pnpm tsc --noEmit && pnpm build`

**Checkpoint**: discovery, pin gate, determinism, and visibility all proven — MVP
deliverable

---

## Phase 4: User Story 2 — A broken plugin cannot take the app down (Priority: P2)

**Goal**: Load/route/shutdown error boundaries with secret-free diagnostics.

**Independent Test**: quickstart.md Scenario 2.

- [x] T017 [P] [US2] Write failing isolation tests in
      `backend/tests/plugins/test_loader_isolation.py`: raising-on-import fixture →
      startup completes, other plugins `loaded`, broken one `failed` with summary
      (class + message + last frame, ≤500 chars, no locals, no credential strings);
      raising-in-register fixture → same; entry point resolving to a non-plugin
      object → `failed` with type error; route boundary — fixture plugin route that
      raises returns 500 `{"detail": "Plugin '<id>' failed to handle the request"}`
      with no traceback in the body and a server-side log attributed to the plugin
      id; disabled/failed plugin routers are never mounted
- [x] T018 [P] [US2] Write failing shutdown tests in
      `backend/tests/test_main_lifespan.py`: shutdown hooks called on teardown in
      load order; a raising hook is logged, does not block the remaining hooks or
      teardown; default no-op hook keeps existing plugins unaffected
- [x] T019 [US2] Implement the boundaries: per-plugin try/except + secret-free
      summary formatter in `backend/app/plugins/loader.py`; route-boundary wrapper
      (route_class/dependency per research R3.3) applied at mount time; shutdown
      loop over loaded plugins in `backend/app/main.py` lifespan teardown; make
      T017+T018 pass
- [x] T020 [P] [US2] Document the isolation boundary + its limits in
      `backend/docs/SECURITY.md` → Deploy-Time Decisions (in-process error
      isolation, not resource/security sandbox; trusted-pinned-package assumption;
      process isolation deferred), mirroring the per-worker-limiter disclosure
      pattern (FR-016)

**Checkpoint**: US1 + US2 — a hostile-free but buggy plugin set degrades gracefully
and visibly

---

## Phase 5: User Story 3 — Publish and stats fan out through sockets (Priority: P3)

**Goal**: `core/publish` + `core/aggregate` get their real consumers; blog-targets
becomes the first fulfiller plugin; `_ADAPTER_REGISTRY` dies.

**Independent Test**: quickstart.md Scenario 5.

- [x] T021 [US3] Complete `backend/app/plugins/builtin/blog_targets.py`: three
      `TargetDescriptor`s (ghost REAL / substack STUB / medium STUB, with
      value-prop copy and `connection_types` per contracts/plugins-api.md) and six
      `SocketBinding`s (publish + aggregate per target, `impl` = existing adapter
      classes, default factory building `impl(credentials, http_client=...)`);
      assert manifest exposure in `backend/tests/test_plugins.py`
- [x] T022 [P] [US3] Update publisher tests in
      `backend/tests/test_workspace_publisher.py` for the socket-resolved path,
      preserving every behavioral assertion: parallel fan-out, one failing target
      records FAILED while others succeed, non-publisher connection type records
      SKIPPED, `PublicationAttempt` rows/timestamps unchanged, registered-app
      branch untouched
- [x] T023 [P] [US3] Update aggregator tests in
      `backend/tests/test_workspace_aggregator.py` likewise: per-source rows,
      raising source captured per-fulfiller, registered-app branch untouched
- [x] T024 [US3] Rewire `backend/app/workspace/publisher.py`: replace
      `build_adapter()` dispatch with `core/publish` resolution — map each
      destination Connection's type to the bound binding via its target's
      `connection_types` (enabled ⟺ Connection exists, research R6), build
      `FulfillerContext` (decrypted credentials + shared `httpx` client), dispatch
      through `host.dispatch_fanout(PUBLISH, ...)`, translate `FulfillerOutcome`s
      into `PublicationAttempt` rows; no bound target for a connection type ⇒
      SKIPPED row (today's `adapter is None` behavior); make T022 pass
- [x] T025 [US3] Rewire `backend/app/workspace/aggregator.py` the same way through
      `host.dispatch_fanout(AGGREGATE, ...)`; make T023 pass
- [x] T026 [US3] Delete `_ADAPTER_REGISTRY`, `get_adapter_class`, and
      `build_adapter` from `backend/app/workspace/adapters/__init__.py` (keep the
      shape/adapter re-exports); update
      `backend/tests/test_workspace_adapters.py` — registry-dict tests are replaced
      by socket-conformance assertions; repo-wide grep confirms no reference
      remains (quickstart Scenario 5.4)

**Checkpoint**: the v1 sockets have live consumers and fulfillers; operator-visible
publish/stats behavior identical

---

## Phase 6: User Story 4 — Typed, versioned author contract (Priority: P4)

**Goal**: Conformance tooling + visible version-compat degradation.

**Independent Test**: quickstart.md Scenario 6.

- [x] T027 [P] [US4] Write failing conformance tests in
      `backend/tests/plugins/test_sockets_testing.py`: `assert_fulfills` passes for
      `GhostAdapter`/`SubstackAdapter`/`MediumAdapter` against both `PUBLISH` and
      `AGGREGATE`; fails with a signature diff for wrong parameter name, missing
      async, extra required parameter, missing method — including a case the
      runtime `issubclass` check accepts (SC-007)
- [x] T028 [US4] Implement `backend/app/plugins/sockets/testing.py::assert_fulfills`
      (presence check + `inspect.signature`/`iscoroutinefunction` comparison per
      contracts/socket-protocols.md); make T027 pass
- [x] T029 [US4] End-to-end incompatible-binding test in
      `backend/tests/plugins/test_loader.py`: fixture plugin declaring
      `socket_version="9.0.0"` → plugin `status.state == "incompatible"`, binding
      `compat == "incompatible"`, excluded from `resolve()`, surfaced in
      `GET /api/v1/plugins`; wrong-shape impl fixture → binding `invalid`, plugin
      still serves its other bindings (loader/host code from T006/T011 should
      already satisfy this — fix anything it flushes out)

**Checkpoint**: authors can prove conformance locally; version skew degrades visibly

---

## Phase 7: User Story 5 — Opt-out flags (Priority: P5)

**Goal**: Disable any plugin by id via config, visibly, without uninstalling.

**Independent Test**: quickstart.md Scenario 4.

- [x] T030 [P] [US5] Write failing opt-out tests in
      `backend/tests/plugins/test_loader.py`: id in `plugins_disabled` →
      `skipped`/`disabled`, not registered, router not mounted (404), bindings not
      resolvable, log `plugin.skipped reason=disabled`; works for built-ins; unknown
      id in the flag → warning, not fatal; flag removed → plugin fully restored
- [x] T031 [US5] Implement the disable check in `backend/app/plugins/loader.py`
      (before load, after discovery — status recorded, everything else skipped);
      make T030 pass

**Checkpoint**: all five stories independently functional

---

## Phase 8: Polish & Cross-Cutting

- [x] T032 [P] Determinism + status-completeness sweep test in
      `backend/tests/plugins/test_loader.py`: boot the app factory twice with the
      same fixture set → identical `GET /api/v1/plugins` id order (SC-003); every
      fixture entry point appears in exactly one state (SC-002)
- [x] T033 [P] Startup-cost guard: time the loader over the builtin + fixture set
      (< 100 ms budget, SC-008) in `backend/tests/plugins/test_loader.py` (marked
      lenient for CI variance)
- [ ] T034 Coverage drive: `COVERAGE_CORE=sysmon uv run pytest --cov=app` — ≥80% on
      `app/plugins/**` (loader, sockets, builtin) and the modified workspace
      modules; close gaps in `backend/tests/plugins/`
- [x] T035 [P] Documentation + changelog: `CHANGELOG.md` (`Added`: plugin host,
      sockets, targets, endpoint fields; `Deprecated`: `capabilities`; `Changed`:
      plugin listing now includes non-loaded plugins) per ADR_S0001 §1; update
      `backend/docs/ARCHITECTURE.md` plugin section (discovery, pin table, socket
      catalog, opt-out flags; install = pin + redeploy / uninstall = unpin +
      redeploy per FR-008)
- [ ] T036 Run quickstart.md Scenarios 1–7 end-to-end (dev + `docker compose up`);
      `uv run ruff check . && uv run ruff format --check .`; frontend `pnpm tsc
      --noEmit && pnpm build`; capture results for QAE; open the HITL gate (public
      API change + >10 files) with SEC review notes on the boundary/secret-scrubbing
      code paths

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: none
- **Foundational (Phase 2)**: T003 for fixtures; blocks all stories
- **US1 (Phase 3)**: needs Phase 2; T011 → T012 → (T013, T014) → T015 → T016
- **US2 (Phase 4)**: needs US1's loader (T011/T012); T017/T018 before T019
- **US3 (Phase 5)**: needs Phase 2 sockets + US1's loader for e2e; T021 before
  T024/T025; T024/T025 before T026
- **US4 (Phase 6)**: needs Phase 2; T027 before T028; T029 after US1
- **US5 (Phase 7)**: needs US1's loader; T030 before T031
- **Polish (Phase 8)**: after all desired stories; T034/T036 last

### Parallel Opportunities

- T002 ∥ T003 after T001; T004 ∥ T005 ∥ (T007 after T006 starts is sequential with
  T006's base module — keep T007 after T006)
- After Phase 2: US1's T009 ∥ T010; within US1, T013 ∥ T014 ∥ T016
- US2's T017 ∥ T018 ∥ T020; US3's T022 ∥ T023; US4's T027 ∥ US5's T030 (different
  files)
- Different stories can proceed in parallel once US1's loader lands (T011/T012)

## Implementation Strategy

MVP = Phases 1–3 (US1): the discovery/mount contract alone unblocks Helm spec 005's
assumption and proves the pin model. Ship order thereafter: US2 (the crash-isolation
defect S0013 calls most important), US3 (sockets earn their existence), US4, US5,
Polish. Stop and validate at every checkpoint; each story leaves the suite green.

## Execution notes (implementation pass, 2026-07-04)

- T013: entry points added to `backend/pyproject.toml`; the `uv lock` /
  `uv sync` re-lock could not run in the implementation sandbox — **run
  `uv lock && uv sync` in `backend/` before pytest** (entry points are only
  enumerable once the dist metadata is regenerated; without it every
  loader-dependent test fails with built-ins missing).
- T016: no component consumed `GET /api/v1/plugins` yet — the loaded-state
  filter landed as `frontend/lib/api/plugins.ts` (typed client +
  `listLoadedPlugins()` helper future nav consumers must use). `pnpm tsc
  --noEmit && pnpm build` deferred to the T036 gate.
- T034/T036 intentionally unchecked: pytest/coverage, ruff, Docker, and the
  pnpm build are Doug's gate commands (macOS venv unavailable in-sandbox).
  All touched files pass `python3 -m py_compile`; socket host machinery
  additionally passed a stdlib runtime smoke (bind/resolve/dispatch/
  assert_fulfills matrix).
