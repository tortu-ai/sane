# Implementation Plan: Extraction Wave 2 — App Registry + Theming to sane-plugins

**Branch**: `004-extraction-wave-2` (in place on `feat/extraction_wave_1`) | **Date**: 2026-07-04 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/004-extraction-wave-2/spec.md`

## Summary

Re-home the app-registry and theming modules into two new sane-plugins pip
packages — `sane-plugin-app-registry` (`core/app-registry/` — manifest
fetch/CRUD service, health poller, `/registry` router, DTOs) and
`sane-plugin-theming` (`core/theming/` — theme service + defaults, `/themes`
router, DTOs) — copying Wave 1's packaging doctrine wholesale. Three things
are genuinely new, all resolved in [research.md](./research.md):
**(1)** the SQLAlchemy models do NOT move — `registered_apps` and `themes`
are FOUNDATIONAL (ADR_S0001 A-half names both), so models/tables/migrations
stay in sane-core and the plugins import them (R2; boundary pinned in
[data-model.md](./data-model.md)); **(2)** the substrate gains the missing
plugin `startup()` lifecycle hook so the poller can move into the plugin
(R4); **(3)** routes keep their exact URLs via explicit `api_prefix`
ClassVars (R6), which is also what lets the frontend defer untouched to
Wave 3 (R8). No sockets are defined (R7 — consumer-first). Ripple: the
Wave-1 packages re-release as 0.1.1 with a widened sane-core range (R9).
Release: sane-core **0.6.0 (BREAKING: registry/themes out of tree)** +
`app-registry-v0.1.0` + `theming-v0.1.0` + `publish-v0.1.1` +
`aggregate-v0.1.1`. This is a **two-repo feature**; the orchestrator commits
per-repo via the build MCP — no git commands in tasks.

## Technical Context

**Language/Version**: Python 3.11–3.12 (both repos). No frontend code changes
(`fe-build` is a regression gate only, R8).

**Primary Dependencies**: Existing only — hatchling, httpx (declared
explicitly by app-registry, already a sane-core dep), pydantic /
pydantic-settings (plugin-local poller settings, R5),
pytest/pytest-asyncio/pytest-cov/ruff. Zero new runtime libraries
(Constitution V holds).

**Storage**: **No tables, enums, columns, or migrations move or change.**
Unlike Wave 1, `data-model.md` EXISTS — not for schema change but to pin the
substrate-owned-model boundary the extraction creates (research R2).
SC-007: autogenerate produces an empty diff.

**Testing**: pytest + pytest-asyncio in both repos. sane-core: full suite via
profile `test`, `COVERAGE_CORE=sysmon`, ≥80% on touched modules.
sane-plugins: per-package suites ≥80% each (Constitution IV) via
`scripts/test.sh` (now four members). Parity rule: relocated assertions from
`test_registry_{service,router,poller}.py` / `test_themes_router.py` are
never weakened.

**Target Platform**: Same as sane-core today. Packages consumed editable from
the sibling checkout in dev; `git+…@<id>-vX.Y.Z#subdirectory=core/<id>`
pre-PyPI elsewhere (Wave 1 R6/R7 posture).

**Project Type**: Web-app substrate + plugin monorepo (backend only).

**Performance Goals**: None new — loader startup budget (<100 ms, spec 002
SC-008) now resolves four external dists, covered by the existing timing
guard; poller cadence/timeout semantics unchanged (R5).

**Constraints**: Route URLs frozen (SC-004 OpenAPI parity); model import
paths frozen (`app.registry.models`, `app.themes.models`); Sane App Contract
untouched (R6); socket catalog untouched (R7); `startup()` hook is additive
only (R4); env var names frozen across the Settings-field move (R5).

**Scale/Scope**: sane-plugins: 2 new packages (~10 source + ~10 test files +
2 pyprojects) + 2 one-line dependency edits (Wave-1 re-releases). sane-core:
8 source files deleted, 4 test files moved out, ~6 files modified
(`base.py`, `loader.py`, `main.py`, `api/v1/router.py`, `config.py`,
`pyproject.toml`), ~5 test files re-pointed/extended, CHANGELOG + 3 docs.
~34 tasks.

## Constitution Check

*GATE: checked against sane-core's constitution AND the sane-plugins repo
constitution (both derive from the pinned Tortu Root canon).*

| Principle | Status | Notes |
|---|---|---|
| I. Phase-Gated Delivery / Plugins-extend-at-sockets | ✅ PASS | Full spec→plan→tasks cycle. Plugins consume only the sanctioned surface — widened list named explicitly in research R3 and documented in PLUGIN_DEV (flagged to HPO); substrate never imports plugin code (R2 makes this structural). Core placement = canonical default capability (ADR_S0005). |
| II. Tests Are the Definition of Done | ✅ PASS | Test tasks precede implementation in every phase; parity oracles are the existing suites (relocated, never weakened) + the SC-004 OpenAPI route-set check; per-plugin 80% floors. |
| III. Security Baseline | ✅ PASS | No auth/session/credential change. Plugin routers reuse `CurrentUser`/`DbSession` (R3) — the same auth gate, not a fork. Poller behavior identical; startup-hook failures are loud, isolated, and secret-free (host summary format reused). Supply chain: exact-version pins per ADR_S0013 §1. |
| IV. Contract-Driven Integration | ✅ PASS | URL/wire contracts frozen and mechanically verified (SC-004/SC-006); the one contract *addition* (`startup()` hook) is additive/MINOR-shaped and rides the 0.6.0 notes; Sane App Contract untouched (R6). |
| V. Stack Discipline | ✅ PASS | Zero new dependencies in either repo. All packaging rides Wave-1 doctrine + Accepted ADRs (S0013/S0005/S0003/S0001). |
| sane-plugins II (per-plugin constitutions are overlays) | ✅ PASS | Both new plugin dirs keep their `.specify/memory/constitution.md` overlays if present; this plan's gates apply to all four members. |
| sane-plugins III (manifest contract stability) | ✅ PASS | New packages start at 0.1.0; Wave-1 packages get a dependency-only 0.1.1 (no manifest change). |

**Workflow gates triggered**: >10 files across two repos → HITL at review;
BREAKING release → upgrade-note review; route-surface *relocation* (same
URLs, new owner) → QAE parity pass on SC-004/SC-006. **Open HPO rulings
before implementation** (research flags): R3 sanctioned-surface widening
(ratify wording), R4 `startup()` hook + ADR_S0013 §5 annotation treatment.
R9 (Wave-1 0.1.1 re-releases) is a finding Doug should see, though it has no
real alternative.

**Post-design re-check**: ✅ PASS — no storage change, no new deps, contract
additive on the hook, subtractive-with-upgrade-note on sane-core's tree.

## Project Structure

### Documentation (this feature)

```text
specs/004-extraction-wave-2/
├── plan.md                     # This file
├── research.md                 # Phase 0 — R1–R10 (Wave-2 deltas over Wave-1 doctrine)
├── data-model.md               # Phase 1 — model-ownership boundary (NEW vs Wave 1: needed)
├── quickstart.md               # Phase 1 — 7 validation scenarios
├── checklists/
│   └── requirements.md         # Spec quality checklist
└── tasks.md                    # Phase 2 — /speckit-tasks output
# no contracts/ — no new HTTP or socket surface: routes relocate URL-identical
# (SC-004 is the contract check); the socket catalog is unchanged (R7)
```

### Source Code

```text
sane-plugins/                                     # REPO 1 (additions)
├── pyproject.toml                                # MODIFY: members += core/app-registry, core/theming;
│                                                 #         sources += sane-plugin-app-registry/theming
├── core/publish/pyproject.toml                   # MODIFY: sane-core>=0.5.0,<0.7; version 0.1.1 (R9)
├── core/publish/CHANGELOG.md                     # MODIFY: 0.1.1 compat re-release entry
├── core/aggregate/pyproject.toml                 # MODIFY: likewise 0.1.1
├── core/aggregate/CHANGELOG.md                   # MODIFY: 0.1.1 entry
├── core/app-registry/
│   ├── pyproject.toml                            # NEW: sane-plugin-app-registry 0.1.0, EP app-registry=,
│   │                                             #      deps sane-core>=0.6.0,<0.7 + httpx (R1)
│   ├── README.md                                 # REWRITE: shipped route/service plugin (supersedes
│   │                                             #          app-registry-socket / SANE_HUB_ENABLED stub)
│   ├── CHANGELOG.md                              # NEW: 0.1.0
│   ├── sane_plugin_app_registry/
│   │   ├── __init__.py                           # NEW
│   │   ├── plugin.py                             # NEW: AppRegistryPlugin (api_prefix="/registry",
│   │   │                                         #      fulfills=[], startup/shutdown own the poller)
│   │   ├── settings.py                           # NEW: poller env settings (R5 — same env names)
│   │   ├── schemas.py                            # MOVED from app/registry/schemas.py
│   │   ├── service.py                            # MOVED from app/registry/service.py (imports re-pointed)
│   │   ├── poller.py                             # MOVED from app/registry/poller.py
│   │   └── router.py                             # MOVED from app/registry/router.py
│   └── tests/
│       ├── conftest.py                           # NEW: async DB fixtures (pattern from sane-core conftest)
│       ├── test_service.py                       # PORTED from tests/test_registry_service.py
│       ├── test_router.py                        # PORTED from tests/test_registry_router.py
│       ├── test_poller.py                        # PORTED from tests/test_registry_poller.py
│       └── test_plugin.py                        # NEW: id/EP/api_prefix/fulfills=[]/lifecycle shape
└── core/theming/
    ├── pyproject.toml                            # NEW: sane-plugin-theming 0.1.0, EP theming=
    ├── README.md                                 # REWRITE (supersedes theming-socket stub; design-agent
    │                                             #          absorption stays W3 per D11/D18)
    ├── CHANGELOG.md                              # NEW: 0.1.0
    ├── sane_plugin_theming/
    │   ├── __init__.py                           # NEW
    │   ├── plugin.py                             # NEW: ThemingPlugin (api_prefix="/themes", fulfills=[])
    │   ├── schemas.py                            # MOVED from app/themes/schemas.py
    │   ├── defaults.py                           # MOVED from app/themes/defaults.py
    │   ├── service.py                            # MOVED from app/themes/service.py
    │   └── router.py                             # MOVED from app/themes/router.py
    └── tests/
        ├── conftest.py                           # NEW
        ├── test_router.py                        # PORTED from tests/test_themes_router.py
        └── test_plugin.py                        # NEW: shape tests

sane-core/                                        # REPO 2 (removals + host addition + rewiring)
├── backend/
│   ├── pyproject.toml                            # MODIFY: plugins group += app-registry/theming 0.1.0,
│   │                                             #         publish/aggregate → 0.1.1; uv sources += 2;
│   │                                             #         [tool.sane.plugins] pins ×4; uv lock
│   ├── app/plugins/base.py                       # MODIFY: add async def startup() no-op hook (R4)
│   ├── app/plugins/loader.py                     # MODIFY: add startup_plugins() dispatcher, status
│   │                                             #         error capture on startup failure (R4)
│   ├── app/main.py                               # MODIFY: lifespan calls startup_plugins(); ALL poller
│   │                                             #         wiring removed
│   ├── app/api/v1/router.py                      # MODIFY: drop registry/themes mounts + imports
│   ├── app/config.py                             # MODIFY: drop registry_health_* fields (R5)
│   ├── app/registry/                             # SHRINKS: keeps __init__.py + models.py ONLY;
│   │   │                                         #          service/router/poller/schemas.py DELETE
│   │   └── __init__.py                           # MODIFY: docstring — substrate-owned models; code
│   │                                             #         lives in sane-plugin-app-registry
│   ├── app/themes/                               # SHRINKS: keeps __init__.py + models.py ONLY;
│   │   │                                         #          service/router/schemas/defaults.py DELETE
│   │   └── __init__.py                           # MODIFY: docstring likewise
│   └── tests/
│       ├── test_registry_service.py              # DELETE (ported)
│       ├── test_registry_router.py               # DELETE (ported)
│       ├── test_registry_poller.py               # DELETE (ported)
│       ├── test_themes_router.py                 # DELETE (ported)
│       ├── test_main_lifespan.py                 # MODIFY: poller cases → startup_plugins dispatch cases
│       ├── test_config.py                        # MODIFY: drop registry_health_* assertions if any
│       ├── test_plugins.py                       # MODIFY: five-plugin expectations (SC-003)
│       ├── test_workspace_publisher.py           # MODIFY: registry fixtures via direct ORM rows (R3)
│       ├── test_workspace_aggregator.py          # MODIFY: likewise
│       ├── plugins/test_no_blog_plugins.py       # MODIFY: likewise (drop app.registry.service import)
│       ├── plugins/test_loader.py                # MODIFY: + startup_plugins isolation cases
│       └── plugins/test_no_wave2_plugins.py      # NEW: US2 degradation matrix
├── CHANGELOG.md                                  # MODIFY: 0.6.0 BREAKING + Added (startup hook)
├── docs/PLUGIN_DEV.md                            # MODIFY: router/service plugin surface (R3), startup
│                                                 #         hook + task-ownership rule (R4)
├── docs/ARCHITECTURE.md                          # MODIFY: plugin section — five plugins, bare-substrate
│                                                 #         capability table, stale-health caveat
└── README.md                                     # MODIFY: 0.6.0 pin/install note (four packages)
```

**Structure Decision**: `app/registry/` and `app/themes/` survive as
model-only packages (stable import paths for substrate consumers and
plugins — research R2), mirroring how `ConnectionType` stayed put in Wave 1.
The host gains exactly one new seam (`startup()`); everything else in
`app/plugins/` is untouched. Extracted modules move verbatim-plus-imports:
`app.registry.X` → `sane_plugin_app_registry.X` internally, model imports
unchanged.

## Complexity Tracking

> No Constitution Check violations — table intentionally empty.
