# Implementation Plan: sane-base CLI v0.1.0 (init / upgrade / doctor)

**Branch**: `001-sane-base-cli` | **Date**: 2026-07-03 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-sane-base-cli/spec.md`

## Summary

Build sane-base v0.1.0 per ADR_S0002: a pipx-installable Python CLI (typer + rich)
with three subcommands. `init` scaffolds a canonical Sane app from a Jinja2-rendered
template tree packaged inside the wheel, writes the `[tool.sane]` manifest, snapshots
foundational Alembic migrations, installs dependencies (uv/pnpm), verifies hello-world
(backend health 200 + prefix-branded frontend landing), and is transactional
(staged render + guarded rollback → empty directory on any failure). `upgrade --check`
renders a best-effort GitHub-Releases CHANGELOG delta; `upgrade` runs the S0001 verify
phase in uv-managed, version-keyed scratch venvs and writes a Markdown+front-matter
report; `doctor` runs a five-check registry as a CI-gateable health table. The CLI
never imports sane-core and never mutates the pin.

## Technical Context

**Language/Version**: Python 3.11+ (CLI-only repo; no frontend in sane-base itself)

**Primary Dependencies**: typer (CLI surface), rich (output), Jinja2 (template
rendering — research R1), tomlkit (round-trip manifest I/O — R7), httpx (GitHub
Releases client — R3). Internal `semver.py` instead of a SemVer dependency (R7).
Build backend: hatchling (src layout, templates as package data — R2). Dev/managed
by uv.

**Storage**: N/A (no database). Durable artifacts: scaffolded file trees, the
`[tool.sane]` manifest, `.sane/verify-reports/*.md`, `~/.sane/venvs/*` scratch cache,
`~/.sane/cache/releases.json` (data-model.md).

**Testing**: pytest + pytest-cov; typer's CliRunner for command tests; respx (or
httpx MockTransport) for the Releases API; golden-file scaffold tests (rendered tree
vs committed fixtures); failure-injection matrix for the init transaction. Coverage
gates: ≥80% overall, **100% on the manifest-writing path** (Constitution II).
Hello-world smoke and real `uv sync`/`pnpm install` run in a marked integration tier
(`-m integration`), skippable where tooling is absent, mandatory in CI.

**Target Platform**: Developer machines (macOS primary, Linux CI); terminal.

**Project Type**: Single project — CLI tool.

**Performance Goals**: `doctor` < 5s (SC-006); `upgrade --check` < 10s online, 5s
network timeout (SC-005); init dominated by dependency install (~minutes, SC-001
budget 10 min); verify re-runs reuse cached venvs (SC-007).

**Constraints**: No runtime import of sane-core ever (Constitution VI / FR-002); no
manifest mutation by any command (FR-003); partial scaffolds forbidden — abort to
empty dir (FR-014); offline-safe: init needs no network for rendering (templates in
wheel), `--check` degrades gracefully (FR-021); pipx-installable single entry point.

**Scale/Scope**: 3 subcommands, ~1500 lines of Python + the scaffold template tree
(ADR_S0002 estimate); template tree mirrors the S0002 §3 canonical app (FastAPI +
Next.js 15 + shadcn baseline per ADR_H0001).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*
*(against sane-base constitution v1.2.0)*

| Principle | Status | Notes |
|---|---|---|
| I. Scaffolding Integrity Is Sacred | ✅ PASS | init implements the full flow (2 prompts, canonical tree, manifest, migration snapshot, dev-server, install, hello-world); transaction design (research R5) enforces the partial-scaffold prohibition; SC-002 tests it exhaustively |
| II. Tests Are the Definition of Done | ✅ PASS | tasks include test tasks per story; coverage gates ≥80% overall + 100% on `manifest.py`; golden-file + failure-injection suites mandated |
| III. Manifest Contract Immutability | ✅ PASS | `[tool.sane]` five-field schema per S0002 §1 (data-model §1); tomlkit round-trip preserves human edits; no command writes the pin (FR-003, SC-004 asserts byte-identity) |
| IV. Dev-Server Pattern Consistency | ✅ PASS | scaffold configures `<prefix>.localhost` (HTTPS best-effort, HTTP fallback) per dev-server-config spec; doctor's `dev-server` check verifies it with exact remediation |
| V. Portfolio Constitution Inheritance | ✅ PASS | template set installs the Portfolio Constitution at `.specify/memory/constitution.md` (mandatory) + Spec-Kit templates/extensions (scaffolding); golden-file test pins its presence |
| VI. Substrate Independence | ✅ PASS | zero sane-core imports; migration snapshot ships inside the template set (R6); verify installs sane-core only into scratch venvs, never into the CLI's environment |

**Post-design re-check (after Phase 1)**: ✅ PASS — data model and CLI contract
introduce no violations; no Complexity Tracking entries needed.

## Project Structure

### Documentation (this feature)

```text
specs/001-sane-base-cli/
├── plan.md              # This file
├── research.md          # Phase 0 output (R1–R7)
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/
│   └── cli-surface.md   # Phase 1 output
├── checklists/
│   └── requirements.md  # Spec quality checklist (complete)
└── tasks.md             # Phase 2 output
```

### Source Code (repository root)

```text
pyproject.toml                     # NEW: packaging (hatchling), deps, entry point
                                   #      [project.scripts] sane-base = "sane_base.cli:app"
LICENSE                            # NEW: Apache 2.0 (repo itself, per S0001 §4)
NOTICE                             # NEW: attribution + portfolio credit
CHANGELOG.md                       # NEW: Keep-a-Changelog, [0.1.0] section
README.md                          # MODIFY: license line MIT→Apache-2.0; install/usage

src/sane_base/
├── __init__.py                    # __version__ (single source, read by --version + manifest)
├── cli.py                         # typer app: root callback (--version), command mounts
├── console.py                     # rich console/theme helpers, error-panel + exit-code map
├── errors.py                      # SaneBaseError hierarchy → exit codes 1/3
├── semver.py                      # strict SemVer 2.0.0 parse/compare (research R7)
├── manifest.py                    # [tool.sane] model, discovery, load/validate, WRITE (100% cov)
├── pin.py                         # SANE_CORE_PIN — the sane-core version this release scaffolds
├── commands/
│   ├── init.py                    # init command: options, prompts, phase orchestration
│   ├── upgrade.py                 # upgrade command: --check / verify dispatch
│   └── doctor.py                  # doctor command: registry run + table render
├── scaffold/
│   ├── context.py                 # render-context builder (prefix, hostname, derived values)
│   ├── render.py                  # Jinja2 env, tree walk, .j2 render, dot.* renames (R1/R2)
│   ├── transaction.py             # staged render + guarded rollback, signal-aware (R5)
│   ├── installer.py               # uv sync / pnpm install / git init subprocess runners
│   ├── devserver.py               # <prefix>.localhost config + best-effort mkcert
│   └── smoke.py                   # hello-world boot: backend health 200 + frontend landing
├── upgrade/
│   ├── releases.py                # GitHub Releases client, cache, delta build (R3)
│   ├── delta.py                   # ReleaseDelta model + rich renderer (BREAKING/SECURITY)
│   ├── scratch.py                 # uv venv cache, stamp validation, rebuild (R4)
│   ├── verify.py                  # suite orchestration in scratch env, migration delta
│   └── report.py                  # VerifyReport model + markdown/front-matter writer
├── doctor/
│   ├── registry.py                # Check/CheckResult/CheckContext + ordered registry
│   └── checks/
│       ├── manifest.py            # manifest-present, manifest-schema, manifest-contract
│       ├── plugins.py             # plugin-compat (sane-plugin.json ranges)
│       └── devserver.py           # <prefix>.localhost resolution + cert WARN
└── templates/                     # scaffold template set — packaged data (R2)
    ├── app/                       # canonical app tree per ADR_S0002 §3
    │   ├── backend/               #   FastAPI shell, alembic snapshot, tests, pyproject.toml.j2
    │   ├── frontend/              #   Next.js 15 shell (ADR_H0001), package.json.j2
    │   ├── config/  deploy/  scripts/  docs/
    │   ├── CHANGELOG.md.j2  README.md.j2  LICENSE  NOTICE.j2  dot.gitignore
    └── speckit/                   # .specify baseline: memory/constitution.md (Portfolio),
                                   #   templates/*, extensions.yml

tests/
├── unit/                          # semver, manifest, context, delta, registry, report
├── commands/                      # CliRunner tests: init/upgrade/doctor contracts, exit codes
├── golden/                        # rendered-scaffold fixtures + comparison tests
│   └── fixtures/demo-app/         #   committed expected tree (normalized timestamps)
└── integration/                   # real uv/pnpm/git + smoke boot + failure-injection matrix
```

**Structure Decision**: Single-project src layout. `scaffold/`, `upgrade/`, and
`doctor/` packages map 1:1 to the three user-story surfaces; `manifest.py`,
`semver.py`, `console.py`, `errors.py` are the shared foundation. Templates are
package data inside `src/sane_base/templates/` (research R2) so the wheel is
self-contained.

## Phases

- **Phase 0 — Research**: complete ([research.md](./research.md), R1–R7). Template
  engine, template storage, Releases failure handling, scratch-venv strategy, atomic
  abort, migration-snapshot source, SemVer/TOML libraries all settled.
- **Phase 1 — Design**: complete ([data-model.md](./data-model.md),
  [contracts/cli-surface.md](./contracts/cli-surface.md),
  [quickstart.md](./quickstart.md)). Manifest schema, verify-report schema, doctor
  registry, exit-code map, prompt/flag surface locked.
- **Phase 2 — Tasks**: [tasks.md](./tasks.md) — TDD-ordered, grouped by user story
  (US1 init P1 → US2 doctor P2 → US3 flag P3 → US4 verify P4), sized one sitting each.
- **Phase 3 — Implementation**: execute tasks.md; checkpoints after each story leave
  the suite green and the CLI shippable (init alone = usable MVP for scaffolding
  the first distributions).
- **Phase 4 — Release**: CHANGELOG `[0.1.0]`, tag `v0.1.0`, wheel+sdist on GitHub
  Releases (constitution Workflow §4); scaffold the first consumer distribution.

## Complexity Tracking

> No Constitution Check violations — table intentionally empty.
