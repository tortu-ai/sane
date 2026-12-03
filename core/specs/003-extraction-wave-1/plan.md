# Implementation Plan: Extraction Wave 1 — Blog Target Fulfillers to sane-plugins

**Branch**: `003-extraction-wave-1` | **Date**: 2026-07-04 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/003-extraction-wave-1/spec.md`

## Summary

Re-home the blog target fulfiller side of the plugin host out of sane-core's tree
into the first two real sane-plugins pip packages: `sane-plugin-publish`
(`core/publish/` — Ghost/Substack/Medium adapters + 3 publish bindings) and
`sane-plugin-aggregate` (`core/aggregate/` — 3 aggregate bindings over the same
adapter classes, via a pip dependency on the publish package). sane-core keeps the
sockets, both dispatch engines, `PublicationAttempt`, and the Sane App Contract
routes untouched (FR-008). sane-core's dev environment consumes the packages back
via uv path sources + `[tool.sane.plugins]` pins so the suite exercises the real
packaged fulfillers; without them, 0.5.0 boots clean and degrades visibly.
Release: sane-core **0.5.0 (BREAKING: built-ins out of tree)** + `publish-v0.1.0` +
`aggregate-v0.1.0`. All mechanism decisions in [research.md](./research.md) R1–R9.
This is a **two-repo feature**: sane-plugins gains the packages; sane-core loses
the code. The orchestrator commits per-repo via the build MCP.

## Technical Context

**Language/Version**: Python 3.11–3.12 (both repos). No frontend code changes
(`fe-build` is a regression gate only).

**Primary Dependencies**: Existing only — hatchling, httpx, PyJWT (Ghost adapter),
pytest/pytest-asyncio/pytest-cov/ruff. New *tooling* concept: uv workspace at
sane-plugins root (R4). Zero new runtime libraries (Constitution V holds; the
plugin packages' deps are a strict subset of what sane-core already ships).

**Storage**: N/A — no tables, enums, or migrations move or change (research R9;
ADR_S0001 A-half). **No data-model.md for this feature** — nothing touches data
shape; this line is the recorded justification.

**Testing**: pytest + pytest-asyncio in both repos. sane-core: full suite via
profile `test`, `COVERAGE_CORE=sysmon`, ≥80% on touched modules (no auth code in
scope). sane-plugins: per-package suites ≥80% each (monorepo Constitution IV),
`assert_fulfills` conformance from sane-core's shipped testing helper (R5).

**Target Platform**: Same as sane-core today (Docker linux / dev macOS). Packages
consumed editable from the sibling checkout in dev; `git+…@<id>-vX.Y.Z` pre-PyPI
elsewhere (R7).

**Project Type**: Web-app substrate + plugin monorepo (backend only).

**Performance Goals**: None new — fan-out concurrency and loader startup budget
(<100 ms, spec 002 SC-008) unchanged; the loader now resolves two external dists,
covered by the existing timing guard.

**Constraints**: Socket Protocols/payloads frozen (MAJOR surface, ADR_S0001 §1);
`PublicationAttempt` semantics byte-compatible (SC-006); plugin ids become
`publish`/`aggregate` pending HPO ruling (research R1 flag); sane-core boots with
empty pin table (built-ins-only) exactly as spec 002 guaranteed.

**Scale/Scope**: sane-plugins: 2 new packages (~8 source + ~6 test files + 3
pyprojects). sane-core: 6 source files deleted, 1 test file deleted, ~5 test files
re-pointed, pyproject + CHANGELOG + 3 docs touched. ~30 tasks.

## Constitution Check

*GATE: checked against sane-core's constitution AND the sane-plugins repo
constitution (both derive from the pinned Tortu Root canon).*

| Principle | Status | Notes |
|---|---|---|
| I. Phase-Gated Delivery / Plugins-extend-at-sockets | ✅ PASS | Full spec→plan→tasks cycle; plugins consume only the public plugin surface (R3) — no substrate reach-ins; core placement = canonical default fulfiller (ADR_S0005). |
| II. Tests Are the Definition of Done | ✅ PASS | Test tasks precede implementation in every phase; parity oracle is the existing suite (assertions may move, never weaken); per-plugin 80% floors. |
| III. Security Baseline | ✅ PASS | No auth/session/credential-storage change. Credential flow unchanged: Fernet decrypt in substrate → `FulfillerContext` → adapter; secret-free error summaries already host-enforced. Supply chain: pin gate + exact versions per ADR_S0013 §1. |
| IV. Contract-Driven Integration | ✅ PASS | The whole feature is the contract working: entry points + pins + typed sockets. No endpoint shapes change (plugin-listing rows change *content*, not schema). |
| V. Stack Discipline | ✅ PASS | Zero new dependencies in either repo; uv workspace is tooling config, not a dependency. Packaging/naming rides Accepted ADRs (S0013/S0005/S0001). |
| sane-plugins II (per-plugin constitutions are overlays) | ✅ PASS | Both plugin dirs keep their `.specify/memory/constitution.md` overlays; this plan's gates apply to both. |
| sane-plugins III (manifest contract stability) | ✅ PASS | Packages start at 0.1.0 — pre-1.0, manifest may still move. |

**Workflow gates triggered**: >10 files across two repos → HITL at review;
`GET /api/v1/plugins` *content* changes (built-in rows disappear, dist names
change) → flagged in the 0.5.0 upgrade note, schema untouched so no SEC review
beyond standard QAE pass. **Open HPO rulings before implementation:** plugin-id
rename (R1), thin-aggregate-package shape (R2), per-plugin tag convention (R7).

**Post-design re-check**: ✅ PASS — no storage, no new deps, contract additive on
the sane-plugins side and subtractive-with-upgrade-note on sane-core's.

## Project Structure

### Documentation (this feature)

```text
specs/003-extraction-wave-1/
├── plan.md                     # This file
├── research.md                 # Phase 0 — R1–R9 (packaging doctrine for all waves)
├── quickstart.md               # Phase 1 — 5 validation scenarios
├── checklists/
│   └── requirements.md         # Spec quality checklist
└── tasks.md                    # Phase 2 — /speckit-tasks output
# no data-model.md — no data-shape changes (research R9); no contracts/ — no new
# HTTP or socket surface (both defined by spec 002's contracts, unchanged)
```

### Source Code

```text
sane-plugins/                                   # REPO 1 (additions)
├── pyproject.toml                              # NEW: uv workspace root (R4, virtual)
├── uv.lock                                     # NEW: workspace lock
├── scripts/test.sh                             # NEW: loop members → pytest
├── core/publish/
│   ├── pyproject.toml                          # NEW: sane-plugin-publish 0.1.0, EP publish=
│   ├── README.md                               # REWRITE: fulfiller package (supersedes engine stub)
│   ├── CHANGELOG.md                            # NEW: 0.1.0
│   ├── sane_plugin_publish/
│   │   ├── __init__.py                         # NEW
│   │   ├── plugin.py                           # NEW: PublishPlugin (targets + 3 publish bindings)
│   │   └── adapters/
│   │       ├── __init__.py                     # NEW: re-exports
│   │       ├── base.py                         # MOVED from sane-core workspace/adapters/base.py
│   │       ├── ghost.py                        # MOVED (imports re-pointed)
│   │       ├── medium.py                       # MOVED
│   │       └── substack.py                     # MOVED
│   └── tests/
│       ├── conftest.py                         # NEW
│       ├── test_adapters.py                    # PORTED from sane-core test_workspace_adapters.py
│       ├── test_conformance.py                 # NEW: assert_fulfills matrix
│       └── test_plugin.py                      # NEW: manifest/targets/bindings shape
└── core/aggregate/
    ├── pyproject.toml                          # NEW: sane-plugin-aggregate 0.1.0, EP aggregate=;
    │                                           #      depends on sane-plugin-publish (R2)
    ├── README.md                               # REWRITE (as above)
    ├── CHANGELOG.md                            # NEW: 0.1.0
    ├── sane_plugin_aggregate/
    │   ├── __init__.py                         # NEW
    │   └── plugin.py                           # NEW: AggregatePlugin (3 aggregate bindings)
    └── tests/
        ├── conftest.py                         # NEW
        └── test_plugin.py                      # NEW: bindings + conformance via shared adapters

sane-core/                                      # REPO 2 (removals + rewiring)
├── backend/
│   ├── pyproject.toml                          # MODIFY: drop blog-targets EP; add [dependency-groups]
│   │                                           #         plugins + [tool.uv.sources] paths +
│   │                                           #         [tool.sane.plugins] pins (R6); uv lock
│   ├── app/plugins/builtin/blog_targets.py     # DELETE
│   ├── app/plugins/builtin/__init__.py         # MODIFY: docstring (design-agent only)
│   ├── app/workspace/adapters/                 # DELETE entire package (5 files)
│   └── tests/
│       ├── test_workspace_adapters.py          # DELETE (ported to plugin suite)
│       ├── test_workspace_publisher.py         # MODIFY: fulfillers from sane_plugin_publish
│       ├── test_workspace_aggregator.py        # MODIFY: likewise
│       ├── test_plugins.py                     # MODIFY: built-in expectations (design-agent only;
│       │                                       #         external dists appear when pinned)
│       └── plugins/test_no_blog_plugins.py     # NEW: US2 degradation matrix (empty pin table)
├── CHANGELOG.md                                # MODIFY: 0.5.0 BREAKING + upgrade note
├── docs/PLUGIN_DEV.md                          # MODIFY: worked example = the real packages
├── docs/ARCHITECTURE.md                        # MODIFY: built-ins list, external-dist consumption
└── README.md                                   # MODIFY: 0.5.0 pin/install note
```

**Structure Decision**: Adapter code moves verbatim-plus-imports into the publish
package (R2); aggregate is a thin binding package by design. sane-core keeps a
single builtin (design-agent) until Wave 3. Everything else in `app/plugins/` and
`app/workspace/` is untouched — the host and the engines are the stable substrate
side of this contract.

## Complexity Tracking

> No Constitution Check violations — table intentionally empty.
