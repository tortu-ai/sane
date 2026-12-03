# Tasks: sane-base CLI v0.1.0 (init / upgrade / doctor)

**Input**: Design documents from `/specs/001-sane-base-cli/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md,
contracts/cli-surface.md, quickstart.md

**Tests**: MANDATORY (Constitution II — every subcommand ships with tests; ≥80%
overall, 100% on the manifest-writing path). Test tasks precede implementation tasks
in every story (TDD: write them, watch them fail, implement).

**Organization**: Grouped by user story; each story is independently implementable
and testable. Each task is sized for one sitting.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on unfinished tasks)
- Paths are repository-root-relative

## Phase 1: Setup (packaging + repo hygiene)

**Purpose**: An installable, lintable, testable empty CLI

- [X] T001 Create `pyproject.toml`: hatchling build backend, src layout, project
      metadata (name `sane-base`, dynamic version from `src/sane_base/__init__.py`,
      `requires-python = ">=3.11"`), dependencies (typer, rich, jinja2, tomlkit,
      httpx), dev group (pytest, pytest-cov, respx, ruff), entry point
      `[project.scripts] sane-base = "sane_base.cli:app"`, ruff + pytest + coverage
      config (fail-under 80), and hatch `force-include`/`artifacts` stanza so
      `src/sane_base/templates/**` (including `dot.*` files) ships as package data
      (research R2). Run `uv lock`. *(Impl note 2026-07-03: done and wheel packaging
      verified; `uv lock` itself still needs one run on a machine with a Python ≥3.11
      interpreter — the implementation sandbox had only 3.10 and no network for uv's
      interpreter download.)*
- [X] T002 Create `src/sane_base/__init__.py` (`__version__ = "0.1.0"`),
      `src/sane_base/cli.py` (typer app with root callback implementing `--version`
      per contracts/cli-surface.md Global), `src/sane_base/console.py` (rich console,
      error-panel helper), `src/sane_base/errors.py` (SaneBaseError hierarchy mapped
      to exit codes 1/3) + smoke test `tests/commands/test_cli_root.py`
      (`--version` output, unknown command → exit 2)
- [X] T003 [P] Add repo-level `LICENSE` (Apache 2.0 full text) and `NOTICE`
      (copyright + portfolio credit) per ADR_S0001 §4; update `README.md` license
      section from "MIT (will inherit…)" to Apache-2.0 with a LICENSE link
- [X] T004 [P] Create `CHANGELOG.md` (Keep-a-Changelog 1.1.0 skeleton with
      `[Unreleased]` section) and `.github/workflows/ci.yml` (ruff check + format
      check + pytest w/ coverage gates on push/PR; integration marker job)

## Phase 2: Foundational (blocking prerequisites)

**Purpose**: The shared modules every command depends on

- [X] T005 [P] Write failing unit tests for SemVer parse/compare (valid/invalid
      strings incl. prerelease/build metadata, ordering table) in
      `tests/unit/test_semver.py`; then implement `src/sane_base/semver.py`
      (strict SemVer 2.0.0 regex + comparable tuple, research R7)
- [X] T006 Write failing unit tests for the manifest module in
      `tests/unit/test_manifest.py`: write→read round-trip of the five v0.1.0 fields
      (data-model §1), preservation of unrelated pyproject content/comments
      (tomlkit), discovery walking up from CWD (app root, inside backend/, not found),
      validation errors per field (missing, wrong type, bad SemVer, bad prefix, bad
      hostname), unknown-key detection. **This path carries the 100% coverage floor.**
- [X] T007 Implement `src/sane_base/manifest.py`: `Manifest` frozen dataclass,
      `ManifestError`, `discover()`, `load()`, `validate()`, `write()` (tomlkit
      round-trip) until T006 is green with 100% coverage; add
      `src/sane_base/pin.py` (`SANE_CORE_PIN` constant — the sane-core version this
      sane-base release scaffolds and the templates target)

**Checkpoint**: Foundation ready — user stories can proceed

## Phase 3: User Story 1 — `sane-base init` (P1) 🎯 MVP

**Goal**: Two prompts → complete, booting, doctor-ready Sane app; any failure →
empty target directory

**Independent Test**: quickstart.md Scenarios 1–3

### Tests first

- [X] T008 [P] [US1] Failing unit tests for input validation + render context in
      `tests/unit/test_scaffold_context.py`: prefix rules
      (`^[a-z][a-z0-9]{1,19}$` accept/reject table), hostname rules, derived values
      (env prefix uppercase, dev hostname `<prefix>.localhost`, ISO-8601
      `scaffolded_at`, `sane_core_version` from pin.py)
- [X] T009 [P] [US1] Failing unit tests for the renderer in
      `tests/unit/test_scaffold_render.py`: `.j2` files rendered with context,
      non-`.j2` copied byte-identical, `dot.gitignore` → `.gitignore` /
      `dot.specify` → `.specify` renames, templated path segments, unknown-variable
      renders fail loudly (StrictUndefined)
- [X] T010 [P] [US1] Failing transaction tests in
      `tests/unit/test_scaffold_transaction.py`: Stage-A failure deletes staging and
      leaves target absent/empty; Stage-B failure empties target; SIGINT during a
      stubbed Stage-B phase triggers rollback; non-empty-target refusal before any
      write; leftover-staging residue detection (research R5, FR-014/FR-015, SC-002)

### Implementation

- [X] T011 [US1] Implement `src/sane_base/scaffold/context.py` (validators + context
      builder) and `src/sane_base/scaffold/render.py` (Jinja2 StrictUndefined env,
      tree walk from `importlib.resources`, `.j2` render, `dot.*` rename) until
      T008–T009 green
- [X] T012 [US1] Implement `src/sane_base/scaffold/transaction.py`: phase model
      (data-model §5), staging dir under target's parent, atomic rename, guarded
      Stage-B rollback with signal handling, residue detection — until T010 green
- [X] T013 [US1] Author the scaffold template set part 1 — backend:
      `src/sane_base/templates/app/backend/` (FastAPI app shell pinned to
      `sane-core=={{ sane_core_version }}` in `pyproject.toml.j2` **including the
      rendered `[tool.sane]` manifest via manifest-consistent template**, health
      endpoint, `alembic/` with env + foundational-migration snapshot copied from the
      pinned sane-core release (research R6), starter `tests/`) per ADR_S0002 §3 tree
      and the sane-core repo shape
- [X] T014 [P] [US1] Author the scaffold template set part 2 — frontend:
      `src/sane_base/templates/app/frontend/` (Next.js 15 App Router shell per
      ADR_H0001: React 19, TypeScript strict, Tailwind 4, shadcn baseline,
      `package.json.j2`, landing page rendering "{{ app_prefix }}" acknowledgment
      with a stable `data-sane-prefix` marker for the smoke check)
- [X] T015 [P] [US1] Author the scaffold template set part 3 — app root + ops:
      `config/` (`{{ env_prefix }}_*` env templates), `deploy/` (Docker Compose dev +
      prod with `<prefix>.localhost` + production hostname substitution),
      `scripts/` (`dev.sh` incl. browser-open to dev URL, `test.sh`, `security.sh`),
      `docs/`, `CHANGELOG.md.j2`, `README.md.j2`, `LICENSE` (Apache 2.0) +
      `NOTICE.j2`, `dot.gitignore` (Sane-stack tailored) — FR-008/016/019
- [X] T016 [P] [US1] Author the scaffold template set part 4 — Spec-Kit baseline:
      `src/sane_base/templates/speckit/` → new app's `.specify/` (Portfolio
      Constitution at `memory/constitution.md` — mandatory, Principle V; template
      set + `extensions.yml` — scaffolding) — FR-017
- [X] T017 [US1] Implement `src/sane_base/scaffold/installer.py` (preflight PATH
      checks for git/uv/node/pnpm with install hints; `git init` + tailored first
      commit; `uv sync`; `pnpm install` — captured output surfaced on failure) and
      `src/sane_base/scaffold/devserver.py` (dev-server config materialization,
      best-effort mkcert with HTTP-fallback notice) — FR-011/012/018
- [X] T018 [US1] Implement `src/sane_base/scaffold/smoke.py`: boot scaffolded backend
      on an ephemeral port → poll health endpoint for 200; boot frontend dev server →
      poll `/` for 200 containing the prefix marker; bounded timeouts,
      process-group teardown in all outcomes — FR-013
- [X] T019 [US1] Implement `src/sane_base/commands/init.py`: argument/option surface,
      two prompts with defaults + re-prompt loops, non-interactive mode rules,
      phase orchestration through the transaction, rich progress checklist, success
      summary panel, failure panel naming phase + retry path — exactly per
      contracts/cli-surface.md `init`
- [X] T020 [P] [US1] Golden-file scaffold tests in `tests/golden/test_scaffold.py` +
      committed fixture tree `tests/golden/fixtures/demo-app/`: render with fixed
      context (frozen timestamp/versions), compare full tree (paths + contents);
      assert manifest five-field shape (SC-008), Apache LICENSE + NOTICE, Portfolio
      Constitution presence, `.gitignore` materialized
- [X] T021 [P] [US1] CLI contract tests in `tests/commands/test_init.py` (CliRunner,
      installer/smoke stubbed): prompt flow incl. defaults + invalid re-prompt,
      `--prefix/--hostname` non-interactive path, non-TTY missing-option → exit 2,
      non-empty-dir refusal, phase-failure → exit 1 + empty dir
- [X] T022 [US1] Integration test (marked `integration`) in
      `tests/integration/test_init_e2e.py`: real end-to-end `init` (uv + pnpm + git +
      smoke boot) on a temp dir; failure-injection matrix (kill network via env stub,
      read-only parent, missing pnpm, SIGINT mid-install) asserting SC-002's
      empty-directory guarantee for every phase

**Checkpoint**: `sane-base init` fully functional — MVP; distributions can be
scaffolded

## Phase 4: User Story 2 — `sane-base doctor` (P2)

**Goal**: Five-check health table, CI-gateable exit codes

**Independent Test**: quickstart.md Scenario 4

### Tests first

- [X] T023 [P] [US2] Failing unit tests for registry + checks in
      `tests/unit/test_doctor_checks.py`: each check's OK/WARN/FAIL matrix per
      data-model §3 (manifest present/absent; schema violations per field; unknown
      keys → WARN; contract field-removal → FAIL, newer scaffolder → WARN;
      plugin ranges incl./excl. pin, unreadable plugin manifest → WARN, zero plugins
      → OK; dev-server loopback resolution mocked, hosts-line remedy text, cert
      WARN); all-rows-always-render incl. skip propagation

### Implementation

- [X] T024 [US2] Implement `src/sane_base/doctor/registry.py` (Check, CheckResult,
      CheckContext, ordered registry, run-all) and
      `src/sane_base/doctor/checks/manifest.py` (`manifest-present`,
      `manifest-schema`, `manifest-contract`) until their T023 cases green
- [X] T025 [P] [US2] Implement `src/sane_base/doctor/checks/plugins.py`
      (`plugin-compat`: locate installed plugins' `sane-plugin.json`, SemVer-range
      containment vs pin) and `src/sane_base/doctor/checks/devserver.py`
      (`dev-server`: `<prefix>.localhost` loopback resolution, `/etc/hosts` remedy,
      cert-location WARN) until their T023 cases green
- [X] T026 [US2] Implement `src/sane_base/commands/doctor.py`: rich table
      (Check/Status/Detail, colored statuses), "Next steps" remedy block, exit-code
      rule (FAIL→1, WARN-only→0), no-app→1 — per contracts/cli-surface.md; CLI tests
      in `tests/commands/test_doctor.py` (fixture app dirs: healthy→0, broken
      manifest→1, outside app→1, WARN-only→0)

**Checkpoint**: init + doctor — a scaffolded app proves itself healthy (SC-003)

## Phase 5: User Story 3 — `sane-base upgrade --check` (P3)

**Goal**: Best-effort flag phase: CHANGELOG delta, zero mutation

**Independent Test**: quickstart.md Scenario 5

### Tests first

- [X] T027 [P] [US3] Failing unit tests for the releases client + delta in
      `tests/unit/test_releases.py` (respx-mocked GitHub API): newer-versions
      selection ascending, Keep-a-Changelog section parse from release bodies,
      BREAKING/Security classification, empty/unparseable body fallback, 5s-timeout +
      403-rate-limit + network-error → `status=unknown` with reason, `GITHUB_TOKEN`
      header pass-through, cache write/read + 24h TTL at `~/.sane/cache` (tmp-pathed)

### Implementation

- [X] T028 [US3] Implement `src/sane_base/upgrade/releases.py` (httpx client, cache,
      delta assembly per data-model §6) and `src/sane_base/upgrade/delta.py`
      (ReleaseDelta rich renderer: current / behind / ahead / unknown panels,
      BREAKING red-bold ⚠, SECURITY badge) until T027 green
- [X] T029 [US3] Implement `--check` mode in `src/sane_base/commands/upgrade.py`
      (manifest discovery, delta render, graceful-degradation exit 0, invalid
      manifest → exit 1 pointing at doctor) + the one-line ambient hint hook in
      `cli.py` (silent on all failures, research R3); CLI tests in
      `tests/commands/test_upgrade_check.py` asserting every contract row **and
      manifest byte-identity before/after each invocation (SC-004)**

**Checkpoint**: flag phase live — cron/dashboard usable

## Phase 6: User Story 4 — `sane-base upgrade` verify (P4)

**Goal**: Scratch-venv verify + report; pin never touched

**Independent Test**: quickstart.md Scenario 6

### Tests first

- [X] T030 [P] [US4] Failing unit tests for scratch-venv management in
      `tests/unit/test_scratch.py` (uv subprocess stubbed): venv path keyed on
      version under `~/.sane/venvs/` (tmp-pathed), stamp lifecycle
      (incomplete→corrupt→rebuild), reuse on valid stamp, `--rebuild` forcing
- [X] T031 [P] [US4] Failing unit tests for the report writer in
      `tests/unit/test_verify_report.py`: front-matter schema per data-model §2
      (clean + failures fixtures), four body sections, adopt vs fix recommendation
      text (adopt = manual-edit instructions, never an auto-bump claim), timestamped
      filename, append-only (existing reports untouched)

### Implementation

- [X] T032 [US4] Implement `src/sane_base/upgrade/scratch.py` (uv venv create/reuse,
      candidate install from GitHub tag per research R4, stamp validation, rebuild)
      until T030 green
- [X] T033 [US4] Implement `src/sane_base/upgrade/verify.py` (temp workspace,
      substrate + app suite execution via scratch interpreter with parseable
      results, Alembic migration-delta collection vs the app's snapshot chain) and
      `src/sane_base/upgrade/report.py` (VerifyReport → markdown/front-matter) until
      T031 green
- [X] T034 [US4] Wire verify mode into `src/sane_base/commands/upgrade.py`:
      candidate resolution (current → "nothing to verify" exit 0), progress output,
      summary table + report path + recommendation, exit codes 0/3/1 per
      contracts/cli-surface.md; CLI tests in `tests/commands/test_upgrade_verify.py`
      (scratch/suites stubbed): clean→0+report, failures→3+report,
      infra-failure→1+**no report**, manifest byte-identity in all outcomes
- [X] T035 [US4] Integration test (marked `integration`) in
      `tests/integration/test_verify_e2e.py`: real uv scratch venv against a local
      fixture "substrate" package (file:// install) + fixture app with one passing
      and one failing suite variant; assert cache reuse on second run (SC-007)

**Checkpoint**: All three commands live — MVP surface complete

## Phase 7: Polish & Cross-Cutting

- [X] T036 [P] Cross-command mutation sweep in
      `tests/commands/test_no_mutation.py`: hash the entire fixture-app tree before/
      after every doctor and upgrade invocation mode — zero diffs (FR-003, SC-004);
      plus a static guard test asserting no `sane_core`/`sane-core` import anywhere
      in `src/sane_base/` (Constitution VI, FR-002)
- [X] T037 Drive coverage to gates: ≥80% overall, 100% on
      `src/sane_base/manifest.py` (`uv run pytest --cov=sane_base
      --cov-report=term-missing`); fill gaps in `tests/`
- [X] T038 [P] Update repo `README.md`: replace stub status with v0.1.0 install
      (pipx + pre-PyPI git URL), three-command usage, exit-code table, doctor-in-CI
      recipe; verify README license line matches T003
- [X] T039 [P] Update `CHANGELOG.md`: `[0.1.0]` release section (Added: init,
      upgrade --check, upgrade verify, doctor; license Apache-2.0 per S0001) —
      Keep-a-Changelog format, per constitution Workflow §4
- [ ] T040 Run quickstart.md Scenarios 1–7 end-to-end on a clean machine/container
      and append a dated Results section to `specs/001-sane-base-cli/quickstart.md`
      (exemplar: sane-core 001-auth-providers)
- [ ] T041 Release gate: QAE review against constitution v1.2.0 (Principles I/II/III
      especially), streetcred/security audit per Workflow §6, then tag `v0.1.0` and
      publish wheel + sdist to GitHub Releases; scaffold a throwaway app from the
      released artifact as the final acceptance check

## Dependencies

- Phase 1 → Phase 2 → Phase 3 (US1) → Phases 4/5/6 → Phase 7
- US2 (doctor) depends only on Foundational (fixture apps can be hand-built), but
  SC-003 ("fresh scaffold passes doctor") needs US1's templates — run T026's
  fresh-scaffold case after T020
- US3 (flag) depends only on Foundational; independent of US1/US2 files
- US4 (verify) depends on US3's `releases.py` (candidate resolution) — only
  story-to-story code dependency
- T041 is last — release gate

## Parallel Opportunities

- Phase 1: T003 ∥ T004 after T001–T002
- Phase 2: T005 ∥ T006 (T007 after T006)
- US1: T008 ∥ T009 ∥ T010 together; T013–T016 (template authoring) mutually
  parallel after T011; T020 ∥ T021 after T019
- Phases 4 and 5 can run as fully parallel tracks after Phase 3 (disjoint files);
  Phase 6 after Phase 5's T028
- Phase 7: T036 ∥ T038 ∥ T039 parallel; T037 after them; T040–T041 last

## Implementation Strategy

MVP = Phases 1–3: `init` alone unblocks scaffolding the first distributions
(ADR_S0002's gating purpose). Doctor (Phase 4) then proves scaffolds stay healthy;
flag (Phase 5) and verify (Phase 6) complete the S0001 procedure. Every checkpoint
leaves the suite green and the CLI installable.
