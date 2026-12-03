<!--
Sync Impact Report
==================
Version change: (template, unversioned) → 1.0.0
Modified principles: n/a (initial ratification)
Added sections:
  - Core Principles (I–III)
  - Plugin Architecture
  - Development Workflow & Quality Gates
  - Governance
Removed sections: none (template placeholders replaced)
Source: derived from Sane Portfolio Constitution + sane-plugins monorepo conventions
-->

# Factory Constitution

The constitution for `plugins/factory/` — the default Produce-stage plugin in the Datamine pipeline (Acquire → Refine → Produce), responsible for using structured assets to produce new things: search results, summaries, compiled reports, generated content, training data, derived datasets. Inherits the [Sane Portfolio Constitution](https://github.com/Tortu-Sane/sane-dev/blob/main/_research/Sane_Portfolio_Constitution_260612.md) as the binding baseline; this document adds plugin-specific overlay principles.

## Core Principles

### I. Produce-Stage Discipline — One-Way Flow, Never Write Back

Factory consumes structured assets from `plugins/foundry/` and produces new artifacts. It MUST NOT write back to acquire-stage data sources or mutate refined assets in Foundry's store. Datamine is unidirectional: Acquire → Refine → Produce. Any side-channel write that updates upstream stages from Factory breaks provenance and makes the pipeline irreproducible. Productions land in Factory's own outputs (search indexes, generated documents, exported datasets) — never inside Quarry's or Foundry's perimeters.

*Rationale: write-back cycles destroy the pipeline's audit guarantee and create cascading invalidation problems that operators can't reason about.*

### II. Tests Are the Definition of Done (Non-Negotiable)

Every plugin feature ships with tests. Coverage floor: 80%+ minimum. Per the Sane Portfolio Constitution Section VII, tests are mandatory; this principle inherits without weakening.

*Rationale: plugin code lands in distributions and runs in operator environments. Untested plugins erode trust in the entire default or companion role.*

### III. Manifest Contract Stability

The plugin manifest (`sane-plugin.json` or `[tool.sane.plugin]` in `pyproject.toml` — settled in S0002 ADR) is a contract. Once shipped in v1.0.0, breaking schema changes require a major version bump.

*Rationale: distributions encode plugin manifests into their setup scripts. Breaking the manifest silently breaks every distribution depending on this plugin.*

## Plugin Architecture

**Type**: `core` (fulfills sane-core socket)
**Socket(s) fulfilled**: `produce-socket` (Datamine Produce stage)
**Capability + target adapters pattern**: yes — Factory is the capability plugin; per-production-mode adapters (search API, browse UI, review queues, summary generators, report compilers, dataset exporters) are target adapters
**Hub-install-only**: no
**Local-first applies**: yes — local production (search, browse, export) is first-class; LLM-backed production (via `plugins/lumen/`) is opt-in

This plugin's full architectural specification will land via the eventual `/specify` Spec-Kit run; this constitution captures the invariants that any future spec MUST respect.

## Development Workflow & Quality Gates

1. **Branch strategy**: short-lived feature branches off `main` of the sane-plugins monorepo. PRs require green CI + at least one approving review (or Doug's explicit bless when solo).
2. **Commit format**: `YY.MM.NN type(scope): description` per the portfolio convention. Scope = the plugin id (e.g., `chore(factory): ...`).
3. **CI gates**: lint + format + tests per the plugin's chosen test framework. Security audit on dependencies.
4. **Versioning**: SemVer at the plugin level. Plugin versions are independent of the sane-plugins monorepo version (no monorepo version).
5. **Documentation**: README.md is the canonical pre-spec reference. Once `/specify` runs, the spec lives under `.specify/specs/`.

## Governance

- This constitution is binding from ratification forward.
- Amendments require: a written rationale, a Doug Daulton approval, and an updated version number per SemVer.
- Plugin-only decisions can be made within this folder with a documented rationale.
- Decisions that affect the plugin's manifest contract, its socket-fulfillment claims, or its capability-+-target shape require an explicit S-series ADR in `sane-dev/adr/`.
- All PRs and reviews verify compliance with this constitution AND the Sane Portfolio Constitution baseline.

**Version**: 1.0.0 | **Ratified**: 2026-06-12 | **Last Amended**: 2026-06-12
