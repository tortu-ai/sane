# Tasks: Extraction Wave 2 — App Registry + Theming to sane-plugins

**Input**: Design documents from `/specs/004-extraction-wave-2/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md,
quickstart.md. **HPO rulings required before T005+** (research flags): R3
sanctioned-surface wording, R4 `startup()` hook + ADR_S0013 §5 annotation
treatment. R9 (Wave-1 0.1.1 re-releases) needs Doug's acknowledgment, not a
design ruling.

**Tests**: MANDATORY (Constitution II; sane-plugins Constitution IV — ≥80%
per plugin). Within every phase, test tasks are written first and MUST fail
before the implementation tasks make them pass. Parity rule: behavioral
assertions from v0.5.0's suite may be *relocated*, never weakened.

**Repos**: `SP` = sane-plugins checkout, `SC` = sane-core checkout (siblings
under the same parent, e.g. `work/projects/sane/`). Paths below are prefixed
accordingly. The orchestrator commits per-repo (build MCP); **no git
commands in tasks**.

**Test gates**: `profile test` = sane-core backend pytest (build MCP job
profile); `profile fe-build` = sane-core frontend typecheck+build.
sane-plugins suites run via `SP/scripts/test.sh` (extended to four members).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: parallelizable (different files, no dependency on incomplete tasks)

## Phase 1: Setup (workspace growth + Wave-1 ripple)

**Purpose**: Grow the uv workspace to four members and clear the R9
dependency ripple so everything downstream resolves.

- [ ] T001 Extend `SP/pyproject.toml`: `[tool.uv.workspace] members +=
      ["core/app-registry", "core/theming"]`; `[tool.uv.sources] +=`
      `sane-plugin-app-registry = { workspace = true }` and
      `sane-plugin-theming = { workspace = true }` (research R1; Wave-1 R4
      layout otherwise untouched)
- [ ] T002 [P] Wave-1 compat re-releases (research R9):
      `SP/core/publish/pyproject.toml` — version 0.1.1, dependency
      `sane-core>=0.5.0,<0.7`; `SP/core/aggregate/pyproject.toml` — version
      0.1.1, same range widening (keep `sane-plugin-publish>=0.1.0,<0.2`);
      add `[0.1.1]` CHANGELOG entries to both ("no code change; sane-core
      0.6 compatibility re-release")
- [ ] T003 [P] Scaffold `SP/core/app-registry/`: `pyproject.toml`
      (name `sane-plugin-app-registry`, version 0.1.0, dependencies
      `["sane-core>=0.6.0,<0.7", "httpx>=0.28.0"]`, entry point
      `app-registry = "sane_plugin_app_registry.plugin:AppRegistryPlugin"`,
      hatchling, `packages = ["sane_plugin_app_registry"]`,
      `[tool.pytest.ini_options]` copied from sane-core); empty
      `sane_plugin_app_registry/__init__.py` (version dunder) and
      `tests/__init__.py`; `CHANGELOG.md` with `[Unreleased]`
- [ ] T004 [P] Scaffold `SP/core/theming/` likewise: `sane-plugin-theming`
      0.1.0, dependencies `["sane-core>=0.6.0,<0.7"]`, entry point
      `theming = "sane_plugin_theming.plugin:ThemingPlugin"`; package +
      tests inits; `CHANGELOG.md`
- [ ] T005 Run `uv lock` at `SP/` and verify `uv sync` resolves all four
      members + editable sane-core; extend `SP/scripts/test.sh` to loop the
      four members (`uv run --package <dist> pytest <dir>/tests --cov`
      fail-under 80 each)

**Checkpoint**: `uv sync` green from `SP/`; four packages importable (two
still empty).

---

## Phase 2: Foundational — the substrate `startup()` hook (blocks the poller move)

**Purpose**: Land the one new host seam (research R4) in sane-core FIRST —
the app-registry package cannot own its poller without it, and it is useful
independent of this wave.

- [ ] T006 [P] Write failing host tests in `SC/backend/tests/plugins/test_loader.py`
      (extend, using the existing fixtures/seams): `startup_plugins()` calls
      `startup()` on every loaded plugin in load order; a plugin without an
      override is a no-op (default hook); a raising `startup()` is logged,
      recorded on that plugin's status error field (visible via
      `all_statuses()` → `GET /api/v1/plugins`), does NOT raise, and does
      NOT prevent later plugins' hooks; `shutdown_plugins()` still runs for
      a plugin whose startup failed. MUST fail (no such function yet)
- [ ] T007 [P] Rewrite the poller cases in `SC/backend/tests/test_main_lifespan.py`
      as lifecycle-dispatch cases: lifespan awaits
      `plugin_loader.startup_plugins()` before yield and
      `shutdown_plugins()` after; a stub plugin's startup-spawned task is
      running during the app's lifetime and cancelled after teardown
      (replaces `test_lifespan_spawns_and_cancels_poller`, preserving its
      spawn/cancel assertions against a stub instead of the registry
      poller); the interval-zero case moves to the plugin suite (T012).
      MUST fail
- [ ] T008 Implement the hook (make T006–T007 pass):
      `SC/backend/app/plugins/base.py` — `async def startup(self) -> None`
      default no-op with the task-ownership docstring (research R4;
      mirror `shutdown()`'s B027 treatment);
      `SC/backend/app/plugins/loader.py` — `async def startup_plugins()`
      (load order, per-plugin try/except, `plugin.startup_failed` log +
      status error capture, reusing `format_error_summary`);
      `SC/backend/app/main.py` — lifespan calls `await
      plugin_loader.startup_plugins()` before `yield` (poller wiring stays
      for now — it dies in T021)
- [ ] T009 Document the hook: `SC/docs/PLUGIN_DEV.md` — lifecycle section
      gains `startup()` + the task-ownership rule ("spawn in startup, cancel
      in shutdown; the host does not track your tasks"); record the
      ADR_S0013 §5 annotation per Doug's R4 ruling

**Checkpoint**: profile `test` green — hook shipped, nothing consumes it
yet; both repos still releasable.

---

## Phase 3: US3 — the packages themselves, standalone, test-first (P3 first for safety)

**Purpose**: Build both packages green in isolation BEFORE sane-core's
cutover, exactly the Wave-1 sequencing that made 003 safe.

- [ ] T010 [P] [US3] Port the registry tests: copy assertions from
      `SC/backend/tests/test_registry_service.py`, `test_registry_router.py`,
      `test_registry_poller.py` into `SP/core/app-registry/tests/`
      `test_service.py` / `test_router.py` / `test_poller.py` (imports from
      `sane_plugin_app_registry.*`; model imports stay `app.registry.models`
      — research R2/R3; keep every fetch-error-taxonomy, ownership-scoping,
      409/400 detail, poller-transition and cancellation assertion; drop
      nothing). Write `tests/conftest.py` with async-DB + user fixtures
      (port the minimal pattern from `SC/backend/tests/conftest.py`; poller
      interval env pinned to 0). Tests MUST fail (no package code yet)
- [ ] T011 [P] [US3] Write `SP/core/app-registry/tests/test_plugin.py`:
      `AppRegistryPlugin` — `id == "app-registry"`, version 0.1.0,
      `api_prefix == "/registry"`, `api_router` is the moved router,
      `fulfills == []` and `targets == []` (research R7 — document the
      no-sockets ruling in the test docstring); `startup()` with
      `REGISTRY_HEALTH_INTERVAL_SECONDS=0` spawns nothing; with a positive
      interval spawns the poll task and `shutdown()` cancels and awaits it
      (research R4/R5). MUST fail
- [ ] T012 [US3] Move the registry code: copy
      `SC/backend/app/registry/{service,poller,router,schemas}.py` to
      `SP/core/app-registry/sane_plugin_app_registry/`, re-point internal
      imports (`app.registry.schemas` → `sane_plugin_app_registry.schemas`
      etc.; `app.registry.models`, `app.deps`, `app.auth.deps`,
      `app.auth.models` imports unchanged — sanctioned surface, research
      R3); add `settings.py` (pydantic-settings model reading
      `REGISTRY_HEALTH_INTERVAL_SECONDS` / `REGISTRY_HEALTH_TIMEOUT_SECONDS`,
      defaults + bounds identical to the removed Settings fields, research
      R5); make T010 pass
- [ ] T013 [US3] Write `SP/core/app-registry/sane_plugin_app_registry/plugin.py`:
      `AppRegistryPlugin(BasePlugin)` — id `app-registry`, name
      "App Registry", version 0.1.0, description, `api_router`/`api_prefix`
      per research R6, `startup()`/`shutdown()` owning the poll task per
      research R4 (uses `app.database.get_sessionmaker` + `settings.py`);
      make T011 pass
- [ ] T014 [P] [US3] Port the themes tests: copy assertions from
      `SC/backend/tests/test_themes_router.py` into
      `SP/core/theming/tests/test_router.py` (default-seeding idempotence,
      neutral-active, activation exclusivity, 404/409 details, owner+name
      conflict); write `tests/conftest.py`; write `tests/test_plugin.py`
      (`id == "theming"`, `api_prefix == "/themes"`, `fulfills == []`,
      no lifecycle overrides). MUST fail
- [ ] T015 [US3] Move the theming code: copy
      `SC/backend/app/themes/{service,router,schemas,defaults}.py` to
      `SP/core/theming/sane_plugin_theming/` with imports re-pointed
      (`app.themes.models` unchanged); write `plugin.py`
      (`ThemingPlugin(BasePlugin)` per research R1/R6/R7); make T014 pass
- [ ] T016 [US3] Wheel smoke test (spec SC-005): `uv build --package` each
      of the four dists from `SP/`; in a throwaway venv install sane-core
      (editable path) + the four wheels and assert
      `entry_points(group="sane.plugins")` contains `app-registry`,
      `theming`, `publish`, `aggregate`, `design-agent`, each resolving;
      record the command sequence in the two new READMEs § Development
- [ ] T017 [P] [US3] Rewrite `SP/core/app-registry/README.md` and
      `SP/core/theming/README.md` as shipped-package docs (what it provides,
      routes served, install = pin + sync, dev loop, test invocation, model
      ownership note pointing at spec 004 data-model.md), superseding the
      stub framing — explicitly retire `app-registry-socket` /
      `theming-socket` / `SANE_HUB_ENABLED` (research R7) and note
      design-agent absorption stays W3 (D11/D18); move surviving stub open
      questions into a "Deferred (wave 3+/spec 005+)" list

**Checkpoint**: `SP/scripts/test.sh` green ×4, ≥80% each; wheels build and
expose entry points. sane-core untouched since Phase 2.

---

## Phase 4: US1 — sane-core consumes the packages; in-tree code deleted (P1) 🎯 MVP

**Goal**: 0.6.0 cutover with byte-for-byte behavior and URL parity.

- [ ] T018 [US1] Capture the parity oracle BEFORE the cutover: dump the
      OpenAPI `(method, path)` set under `/api/v1/registry` and
      `/api/v1/themes` from a v0.5.0-state app into
      `SC/backend/tests/plugins/route_parity_wave2.json`, and write
      `SC/backend/tests/plugins/test_route_parity_wave2.py` asserting the
      running app (with plugins pinned) serves exactly that set (spec
      SC-004). Passes now; MUST still pass after T021
- [ ] T019 [US1] Re-point substrate fixtures off plugin internals
      (data-model.md test-fixture rule): in
      `SC/backend/tests/test_workspace_publisher.py`,
      `test_workspace_aggregator.py`, and
      `SC/backend/tests/plugins/test_no_blog_plugins.py`, replace
      `app.registry.service` / `app.registry.schemas` usage with direct
      `RegisteredApp(...)` ORM construction (inline manifest dicts); keep
      every behavioral assertion identical
- [ ] T020 [US1] Wire consumption in `SC/backend/pyproject.toml`:
      `[dependency-groups] plugins` → `sane-plugin-publish==0.1.1`,
      `sane-plugin-aggregate==0.1.1`, `sane-plugin-app-registry==0.1.0`,
      `sane-plugin-theming==0.1.0`; `[tool.uv.sources]` += editable paths
      `../../sane-plugins/core/{app-registry,theming}`;
      `[tool.sane.plugins]` pins ×4 matching; update
      `SC/backend/tests/test_plugins.py` expectations to the five-plugin
      listing (spec SC-003) — dists/versions per row; run
      `uv lock && uv sync` in `SC/backend/`
- [ ] T021 [US1] Delete the in-tree code and rewire the substrate:
      delete `SC/backend/app/registry/{service,router,poller,schemas}.py`
      and `SC/backend/app/themes/{service,router,schemas,defaults}.py`;
      `SC/backend/app/api/v1/router.py` — drop both mounts + imports;
      `SC/backend/app/main.py` — drop the poller import, task spawn, and
      cancel block (startup_plugins from T008 remains);
      `SC/backend/app/config.py` — drop `registry_health_*` fields
      (research R5) and adjust `SC/backend/tests/test_config.py` if it
      references them; update `app/registry/__init__.py` +
      `app/themes/__init__.py` docstrings (substrate-owned models; code in
      sane-plugins); delete
      `SC/backend/tests/{test_registry_service,test_registry_router,test_registry_poller,test_themes_router}.py`
      (ported in Phase 3); re-run `uv lock && uv sync`
- [ ] T022 [US1] Sweep for dead references:
      `grep -rn "registry.service\|registry.router\|registry.poller\|registry.schemas\|themes.service\|themes.router\|themes.schemas\|themes.defaults\|registry_health" SC/backend/app SC/backend/tests SC/backend/pyproject.toml`
      — fix every hit except models-module docstrings and CHANGELOG/specs
      history (spec SC-002); check `SC/docs/` prose for stale "in-tree
      registry/themes" claims
- [ ] T023 [US1] **Test gate**: run profile `test` (`COVERAGE_CORE=sysmon`,
      ≥80% on touched modules). Suite MUST be green with the four packages
      supplying publish/aggregate fulfillers AND registry/themes routes;
      T018's parity test green. Fix regressions here, weakening nothing

**Checkpoint**: sane-core has no in-tree registry/themes logic; suite green
through the packages at unchanged URLs — the MVP deliverable.

---

## Phase 5: US2 — degradation without the plugins (P2)

**Goal**: 0.6.0 boots and fails soft, loudly, when the packages are absent.

- [ ] T024 [P] [US2] Write `SC/backend/tests/plugins/test_no_wave2_plugins.py`
      (spec 002 seams — `SANE_PYPROJECT_PATH` at a `tmp_path` pyproject with
      an empty pin table, entry-point provider filtered to sane-core's own
      dist): app factory boots; plugin listing shows `design-agent` only;
      `/api/v1/registry` and `/api/v1/themes` return 404 (US2.2); no task
      named `registry-health-poller` (or plugin-spawned equivalent) exists;
      with pre-seeded `RegisteredApp` rows the publisher/aggregator
      registered-app paths behave identically to the pinned case (US2.3 —
      direct ORM seeding per T019's pattern). Pin-down test: pass unless a
      real gap surfaces
- [ ] T025 [US2] Extend `SC/backend/tests/plugins/test_loader.py`: pin
      `sane-plugin-app-registry` at a non-installed version via the seam →
      `PluginLoadError` / `plugin.missing` naming the distribution (US2.4,
      re-verified against the new dist names)
- [ ] T026 [US2] Document the failure modes:
      `SC/docs/ARCHITECTURE.md` plugin section — the five-plugin roster, a
      bare-substrate capability table (what 404s, what still works), and the
      **stale-health caveat** (rows persist and are consumed by the engines,
      but `last_health_at` stops advancing without app-registry installed);
      note the R6 wave-1 consequence still holds (sync with default groups
      or boot fails on the pins)

**Checkpoint**: presence and absence paths both proven.

---

## Phase 6: Polish, docs, release prep

- [ ] T027 [P] `SC/CHANGELOG.md`: add `[0.6.0]` — `BREAKING` (registry +
      theming extracted, routes 404 without pins+install — include the exact
      four-pin TOML snippet and `git+…@<id>-v0.1.x#subdirectory=core/<id>`
      forms; `Settings.registry_health_*` fields removed, env var names
      unchanged), `Added` (plugin `startup()` lifecycle hook; consumption of
      the two new dists), upgrade-procedure line (S0001 flag → verify → fix
      → adopt)
- [ ] T028 [P] Finish `SC/docs/PLUGIN_DEV.md`: the router/service plugin
      surface list (research R3 — per Doug's ruling wording), worked example
      updated to mention both plugin shapes (fulfiller: publish; router/
      service + background task: app-registry)
- [ ] T029 [P] `SP/core/app-registry/CHANGELOG.md` +
      `SP/core/theming/CHANGELOG.md`: move `[Unreleased]` to `[0.1.0]` with
      provenance lines (extracted from sane-core v0.5.0 `app/registry/`,
      `app/themes/`); confirm pyproject versions; note tags
      `app-registry-v0.1.0` / `theming-v0.1.0` (Wave-1 R7 convention)
- [ ] T030 [P] `SC/README.md`: refresh the plugins paragraph (built-in =
      design-agent; publish/aggregate/app-registry/theming consumed from
      sane-plugins by pin) and the dev-setup note (sibling checkout, default
      groups)
- [ ] T031 **Test gate**: profile `test` full green re-run after doc/manifest
      churn; `uv run ruff check . && uv run ruff format --check .` in
      `SC/backend/`; ruff clean across the `SP/` workspace
- [ ] T032 **Test gate**: profile `fe-build` (frontend typecheck + build) —
      regression only; **zero frontend diffs** in this wave (spec FR-014 /
      SC-001; research R8)
- [ ] T033 Run `SP/scripts/test.sh` (four suites, ≥80% each) and the T016
      wheel smoke once more from a clean `uv sync`; execute quickstart.md
      Scenarios 1–7 end-to-end against a running dev instance; capture
      outputs for QAE; open the HITL gate (two repos, >10 files, BREAKING)
      with the R3/R4 rulings + R9 acknowledgment recorded
- [ ] T034 Release prep checklist (no git actions — orchestrator executes):
      order per research R10 — (1) tags `publish-v0.1.1` +
      `aggregate-v0.1.1`, (2) tags `app-registry-v0.1.0` + `theming-v0.1.0`,
      (3) sane-core `v0.6.0`; verify `[tool.sane.plugins]` pins and every
      dependency range match the tagged versions; hand the release summary
      to Doug

---

## Dependencies & Execution Order

- **Phase 1**: T001 → (T002 ∥ T003 ∥ T004) → T005
- **Phase 2**: (T006 ∥ T007) → T008 → T009. Needs the R4 ruling; independent
  of Phase 1 except T005's lock refresh ordering (run Phase 2 in SC freely)
- **Phase 3**: needs Phase 1 (workspace) + Phase 2 (startup hook — T011/T013
  test/implement against it). (T010 ∥ T011) → T012 → T013;
  T014 → T015 (∥ registry chain); T016 after T013+T015+T002; T017 ∥ after
  T013/T015
- **Phase 4**: needs Phase 3 complete. T018 FIRST (oracle captured pre-cut)
  → T019 → T020 → T021 → T022 → T023
- **Phase 5**: needs T023. (T024 ∥ T025) → T026
- **Phase 6**: needs Phases 4–5. T027–T030 ∥; T031 → T032 → T033 → T034

## Implementation Strategy

Land the substrate's startup hook first (Phase 2) — it is additive, useful
alone, and unblocks the poller move. Build both packages standalone (Phase
3 = US3) so the sane-core cutover (Phase 4 = US1) is a wiring change with
green oracles on both sides — including the pre-captured OpenAPI route set
(T018), which is what makes "same URLs, new owner" a checked fact instead
of a hope. Then pin the degradation contract (Phase 5 = US2). Stop at every
checkpoint; each phase leaves both repos releasable. The two HPO flags (R3
surface wording, R4 hook/ADR treatment) gate T005+ — get rulings before
Phase 2 implementation starts.
