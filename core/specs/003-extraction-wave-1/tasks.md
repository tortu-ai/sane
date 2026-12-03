# Tasks: Extraction Wave 1 — Blog Target Fulfillers to sane-plugins

**Input**: Design documents from `/specs/003-extraction-wave-1/`

**Prerequisites**: plan.md, spec.md, research.md, quickstart.md. **HPO rulings
required before T007+** (research flags): R1 plugin-id rename, R2 thin-aggregate
shape, R7 tag convention.

**Tests**: MANDATORY (Constitution II; sane-plugins Constitution IV — ≥80% per
plugin). Within every phase, test tasks are written first and MUST fail before the
implementation tasks make them pass. Parity rule: behavioral assertions from
v0.4.0's suite may be *relocated*, never weakened.

**Repos**: `SP` = sane-plugins checkout, `SC` = sane-core checkout (siblings under
the same parent, e.g. `work/projects/sane/`). Paths below are prefixed
accordingly. The orchestrator commits per-repo (build MCP); no git commands in
tasks.

**Test gates**: `profile test` = sane-core backend pytest (build MCP job profile);
`profile fe-build` = sane-core frontend typecheck+build. sane-plugins suites run
via `uv run --package <dist> pytest` until a monorepo profile exists.

> **Execution note (2026-07-04, implementation agent):** all file-level work
> for T001–T017 and T019–T025 is done. The implementation sandbox has no
> network, so every `uv lock` / `uv sync` / `uv build` / pytest invocation is
> deferred to the orchestrator's build MCP gates: **T004** (script written;
> lock+sync pending), **T011** (command sequence recorded in
> `SP/core/publish/README.md` § Development; run pending), and the `uv lock &&
> uv sync` steps inside **T015/T016** (pyproject wiring + deletions complete).
> T018, T026–T030 remain open for the gates. Rulings encoded: R1 ids
> `publish`/`aggregate`; R2 thin aggregate (targets shared, adapters live once
> in publish); R7 tags `publish-v0.1.0`/`aggregate-v0.1.0`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: parallelizable (different files, no dependency on incomplete tasks)

## Phase 1: Setup (sane-plugins workspace)

**Purpose**: Stand up the uv workspace + empty package skeletons every story needs.

- [x] T001 Create the workspace root `SP/pyproject.toml` per research R4: virtual
      project (`[tool.uv] package = false`), `[tool.uv.workspace] members =
      ["core/publish", "core/aggregate"]`, `[tool.uv.sources]` — `sane-core =
      { path = "../sane-core/backend", editable = true }` and
      `sane-plugin-publish = { workspace = true }` — and `[dependency-groups] dev`
      (pytest, pytest-asyncio, pytest-cov, ruff, pinned to sane-core's floors)
- [x] T002 [P] Scaffold `SP/core/publish/`: `pyproject.toml` per research R1
      (name `sane-plugin-publish`, version 0.1.0, `dependencies =
      ["sane-core>=0.5.0,<0.6"]` — dev-resolved via the workspace source — entry
      point `publish = "sane_plugin_publish.plugin:PublishPlugin"`, hatchling,
      `packages = ["sane_plugin_publish"]`); empty `sane_plugin_publish/__init__.py`
      (version dunder) and `tests/__init__.py`; `CHANGELOG.md` with an
      `[Unreleased]` section
- [x] T003 [P] Scaffold `SP/core/aggregate/` likewise: `sane-plugin-aggregate`
      0.1.0, `dependencies = ["sane-core>=0.5.0,<0.6",
      "sane-plugin-publish>=0.1.0,<0.2"]`, entry point `aggregate =
      "sane_plugin_aggregate.plugin:AggregatePlugin"`; package + tests inits;
      `CHANGELOG.md`
- [ ] T004 Run `uv lock` at `SP/` and verify `uv sync` resolves the workspace
      (both members + editable sane-core from the sibling checkout); add
      `SP/scripts/test.sh` that runs
      `uv run --package sane-plugin-publish pytest core/publish/tests` then
      `uv run --package sane-plugin-aggregate pytest core/aggregate/tests`
      (with `--cov` at 80% fail-under each)

**Checkpoint**: `uv sync` green from `SP/`; both packages importable (empty).

---

## Phase 2: Foundational — US3 first (the packages themselves, test-first)

**Purpose**: Build both packages standalone before sane-core changes at all —
US3's independence is what makes US1's cutover safe.

- [x] T005 [P] [US3] Port the adapter behavior tests: copy
      `SC/backend/tests/test_workspace_adapters.py` assertions into
      `SP/core/publish/tests/test_adapters.py` (imports from
      `sane_plugin_publish.adapters.*`; keep every Ghost JWT/publish/get_stats and
      Substack/Medium stub assertion; drop nothing). Add
      `SP/core/publish/tests/conftest.py` with pytest config parity (asyncio_mode
      auto via a `pyproject` `[tool.pytest.ini_options]` block copied from
      sane-core's, filterwarnings error). Tests MUST fail (no adapters yet)
- [x] T006 [P] [US3] Write `SP/core/publish/tests/test_conformance.py`:
      `assert_fulfills(GhostAdapter|SubstackAdapter|MediumAdapter, PUBLISH)` and
      `(…, AGGREGATE)` — full 3×2 matrix (spec SC-004); and
      `SP/core/publish/tests/test_plugin.py`: `PublishPlugin` manifest exposes
      exactly 3 `TargetDescriptor`s (ghost REAL / substack STUB / medium STUB,
      `connection_types` preserved from v0.4.0 `blog_targets.py`) and exactly 3
      `SocketBinding`s, all `socket == "core/publish"`, `socket_version ==
      "1.0.0"`, target ids matching descriptors. MUST fail
- [x] T007 [US3] Move the adapter code: copy
      `SC/backend/app/workspace/adapters/{base,ghost,medium,substack}.py` to
      `SP/core/publish/sane_plugin_publish/adapters/`, re-point internal imports
      (`app.workspace.adapters.base` → `sane_plugin_publish.adapters.base`;
      `app.connections.models.ConnectionType` import unchanged — substrate
      surface per research R3); write `adapters/__init__.py` re-exporting
      `PlatformAdapter`, `SaneContent`, `PublishResult`, `PlatformStats`,
      `GhostAdapter`, `MediumAdapter`, `SubstackAdapter`; make T005 pass
- [x] T008 [US3] Write `SP/core/publish/sane_plugin_publish/plugin.py`:
      `PublishPlugin(BasePlugin)` — id `publish` (per HPO ruling on research R1),
      name "Publish Targets", version 0.1.0, the 3 `TargetDescriptor`s and 3
      `core/publish` bindings carried over from
      `SC/backend/app/plugins/builtin/blog_targets.py` (publish bindings only);
      make T006 pass
- [x] T009 [P] [US3] Write `SP/core/aggregate/tests/test_plugin.py`:
      `AggregatePlugin` exposes exactly 3 bindings, all `socket ==
      "core/aggregate"`, impls imported from `sane_plugin_publish.adapters`;
      `assert_fulfills` passes for each impl against `AGGREGATE`; plugin declares
      NO targets of its own unless HPO's R2 ruling says otherwise (document the
      ruling in the test docstring). MUST fail
- [x] T010 [US3] Write `SP/core/aggregate/sane_plugin_aggregate/plugin.py`:
      `AggregatePlugin(BasePlugin)` — id `aggregate`, version 0.1.0, 3
      `core/aggregate` bindings over the shared adapter classes (research R2);
      make T009 pass
- [ ] T011 [US3] Wheel smoke test (spec SC-005): `uv build --package
      sane-plugin-publish` and `--package sane-plugin-aggregate` from `SP/`;
      in a throwaway venv install sane-core (editable path) + both wheels and
      assert `importlib.metadata.entry_points(group="sane.plugins")` contains
      `publish` and `aggregate` resolving to the plugin classes; record the
      command sequence in `SP/core/publish/README.md` § Development
- [x] T012 [P] [US3] Rewrite `SP/core/publish/README.md` and
      `SP/core/aggregate/README.md` as shipped-package docs (what it fulfills,
      install = pin + `uv add`/pip install, dev loop, test invocation), replacing
      the pre-002 engine-extraction framing — cite `docs/Extraction_Inventory_v2.md`
      delta 1 and note the superseded stub text; move unanswered stub "open
      questions" into a short "Deferred (wave 2+/spec 004+)" list

**Checkpoint**: `SP/scripts/test.sh` green, both packages ≥80% coverage, wheels
build and expose entry points. sane-core untouched so far.

---

## Phase 3: US1 — sane-core consumes the packages; in-tree code deleted (P1) 🎯 MVP

**Goal**: 0.5.0 cutover with byte-for-byte behavior parity.

- [x] T013 [US1] Re-point sane-core's consumer tests BEFORE deleting code
      (they must fail against the not-yet-wired packages, proving the seam):
      in `SC/backend/tests/test_workspace_publisher.py` and
      `test_workspace_aggregator.py`, change adapter imports/monkeypatch targets
      from `app.workspace.adapters.ghost` to `sane_plugin_publish.adapters.ghost`;
      keep every behavioral assertion identical (parallel fan-out, FAILED-vs-
      succeeded rows, SKIPPED for non-platform types, registered-app branches,
      timestamps)
- [x] T014 [US1] Update `SC/backend/tests/test_plugins.py` built-in expectations:
      discovery lists `design-agent` (dist `sane-core`) as the only built-in;
      when the external dists are pinned+installed, `publish` and `aggregate`
      rows appear with `distribution == "sane-plugin-publish"|"sane-plugin-aggregate"`
      and `status.state == "loaded"` (spec US1.1); adjust any test that asserted
      `blog-targets`
- [x] T015 [US1] Wire consumption in `SC/backend/pyproject.toml` per research R6:
      add `[dependency-groups] plugins = ["sane-plugin-publish==0.1.0",
      "sane-plugin-aggregate==0.1.0"]`; `[tool.uv.sources]` path+editable entries
      for both (relative `../../sane-plugins/core/{publish,aggregate}`);
      `[tool.sane]` + `[tool.sane.plugins]` exact-version pins; run
      `uv lock && uv sync` in `SC/backend/`
- [x] T016 [US1] Delete the in-tree fulfiller side:
      `SC/backend/app/plugins/builtin/blog_targets.py`,
      `SC/backend/app/workspace/adapters/` (entire package),
      `SC/backend/tests/test_workspace_adapters.py`; remove the `blog-targets`
      entry point from `SC/backend/pyproject.toml`; update
      `SC/backend/app/plugins/builtin/__init__.py` docstring (design-agent only);
      re-run `uv lock && uv sync`
- [x] T017 [US1] Sweep for dead references: `grep -rn "workspace.adapters\|workspace/adapters\|blog_targets\|blog-targets"
      SC/backend/app SC/backend/tests SC/backend/pyproject.toml` — fix every hit
      except CHANGELOG/specs history (spec SC-002); check
      `SC/backend/docs/` and `SC/docs/` prose mentions for staleness
- [ ] T018 [US1] **Test gate**: run profile `test` (sane-core backend pytest,
      `COVERAGE_CORE=sysmon`, ≥80% on touched modules). Suite MUST be green with
      the packages supplying all publish/aggregate fulfillers. Fix regressions
      here, weakening nothing

**Checkpoint**: sane-core has no in-tree blog code; suite green through the
packages — the MVP deliverable.

---

## Phase 4: US2 — degradation without the plugins (P2)

**Goal**: 0.5.0 boots and fails soft, loudly, when the packages are absent.

- [x] T019 [P] [US2] Write `SC/backend/tests/plugins/test_no_blog_plugins.py`
      (using spec 002's seams — `SANE_PYPROJECT_PATH` at a `tmp_path` pyproject
      with an empty/absent `[tool.sane.plugins]`, entry-point provider filtered to
      sane-core's own dist): app factory boots; `GET /api/v1/plugins` lists
      `design-agent` only; `host.resolve(PUBLISH)` and `resolve(AGGREGATE)` return
      no bindings; publish to a platform connection records SKIPPED with the
      no-fulfiller detail (US2.2); aggregator row carries the degradation detail
      (US2.3). MUST fail if any behavior regressed, pass otherwise — this is a
      pin-down test; fix the code only if it flushes out a real gap
- [x] T020 [US2] Verify-and-pin the `plugin.missing` path against the new dists
      (US2.4): extend `SC/backend/tests/plugins/test_loader.py` with a case
      pinning `sane-plugin-publish` at a non-installed version via the seam —
      expect `PluginLoadError` naming the distribution (existing host behavior;
      assert the message names the real dist name)
- [x] T021 [US2] Document the failure modes: `SC/backend/docs/ARCHITECTURE.md`
      plugin section — external-dist consumption, what a bare substrate can and
      cannot do after 0.5.0; note the R6 consequence that installing without the
      `plugins` dependency-group while the pin table names them is a hard
      `plugin.missing` boot failure ("sync with default groups")

**Checkpoint**: both presence and absence paths proven.

---

## Phase 5: Polish, docs, release prep

- [x] T022 [P] `SC/CHANGELOG.md`: add `[0.5.0]` with `BREAKING` (blog built-ins
      extracted; plugin ids `blog-targets` → `publish` + `aggregate`; apps keep
      blog publishing by adding `[tool.sane.plugins]` pins + installing the two
      packages — include the exact TOML snippet and the `git+…@publish-v0.1.0`
      pre-PyPI form per research R7), `Added` (consumption of external plugin
      dists in the dev environment), and the upgrade procedure line (S0001
      flag → verify → fix → adopt)
- [x] T023 [P] Update `SC/docs/PLUGIN_DEV.md`: the worked example becomes the real
      out-of-tree packages (pyproject anatomy per research R1, entry point, pin,
      dev loop against a substrate checkout, `assert_fulfills` usage); link
      sane-plugins as the canonical catalog
- [x] T024 [P] `SP/core/publish/CHANGELOG.md` + `SP/core/aggregate/CHANGELOG.md`:
      move `[Unreleased]` to `[0.1.0]` with provenance lines (extracted from
      sane-core v0.4.0 `blog_targets.py` + `workspace/adapters/`); confirm
      versions in both pyprojects; note the tag names `publish-v0.1.0` /
      `aggregate-v0.1.0` (research R7 — pending HPO confirmation)
- [x] T025 [P] `SC/README.md`: refresh the plugins paragraph (built-ins =
      design-agent; blog targets consumed from sane-plugins by pin) and the
      dev-setup note (sibling checkout expectation, default dependency groups)
- [ ] T026 **Test gate**: profile `test` full green re-run after doc/manifest
      churn; `uv run ruff check . && uv run ruff format --check .` in
      `SC/backend/`; ruff clean in `SP/` (workspace dev group)
- [ ] T027 **Test gate**: profile `fe-build` (frontend typecheck + build) —
      regression only; zero frontend diffs expected in this wave (spec SC-001)
- [ ] T028 Run `SP/scripts/test.sh` (both plugin suites, coverage ≥80% each) and
      the wheel smoke from T011 once more from a clean `uv sync`; capture outputs
      for QAE
- [ ] T029 Execute quickstart.md Scenarios 1–5 end-to-end against a running dev
      instance; capture results for QAE; open the HITL gate (>10 files, two
      repos, BREAKING release) with the R1/R2/R7 rulings recorded
- [ ] T030 Release prep checklist (no git actions — orchestrator executes):
      confirm order of operations per research R7 — (1) sane-plugins tags
      `publish-v0.1.0` + `aggregate-v0.1.0`, (2) sane-core `v0.5.0`; verify
      `[tool.sane.plugins]` pins and dependency ranges match the tagged versions;
      hand the release summary to Doug

---

## Dependencies & Execution Order

- **Phase 1**: T001 → (T002 ∥ T003) → T004
- **Phase 2**: (T005 ∥ T006) → T007 → T008; (T009 after T007) → T010; T011 after
  T008+T010; T012 ∥ anytime after T008/T010
- **Phase 3**: needs Phase 2 complete (packages must exist before sane-core pins
  them). T013 ∥ T014 → T015 → T016 → T017 → T018
- **Phase 4**: needs T018. T019 ∥ T020 → T021
- **Phase 5**: needs Phases 3–4. T022–T025 ∥; T026 → T027 → T028 → T029 → T030

## Implementation Strategy

Build the packages first and prove them standalone (Phase 2 = US3) so the sane-core
cutover (Phase 3 = US1) is a wiring change with a green oracle on both sides, then
pin the degradation contract (Phase 4 = US2). Stop at every checkpoint; each phase
leaves both repos releasable. The three HPO flags (R1 id rename, R2 aggregate
shape, R7 tags) gate T007+ — get rulings before starting Phase 2 implementation
tasks.
