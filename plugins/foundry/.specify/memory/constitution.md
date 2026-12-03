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

# Foundry Constitution

The constitution for `plugins/foundry/` — the default Refine-stage plugin in the Datamine pipeline (Acquire → Refine → Produce), responsible for classifying, extracting metadata, enriching, deduplicating, and normalizing raw material into structured, queryable assets. Inherits the [Sane Portfolio Constitution](https://github.com/Tortu-Sane/sane-dev/blob/main/_research/Sane_Portfolio_Constitution_260612.md) as the binding baseline; this document adds plugin-specific overlay principles.

## Core Principles

### I. Refine-Stage Discipline — Shape It, Don't Decide What's Next

Foundry takes raw payloads from `plugins/quarry/` and emits structured assets. It owns the Refine verb in its entirety: classify, extract metadata, enrich, deduplicate, normalize. It MUST NOT make decisions about WHERE or HOW the resulting structured asset will be USED — that is `plugins/factory/`'s domain (Produce stage). Foundry's output is a typed, queryable asset and provenance — never a destination, never a derived product, never a side effect outside the Refine perimeter.

*Rationale: if Foundry starts producing derivatives, the Datamine pipeline collapses into a monolith and Factory loses its single responsibility.*

### II. Tests Are the Definition of Done (Non-Negotiable)

Every plugin feature ships with tests. Coverage floor: 80%+ minimum. Per the Sane Portfolio Constitution Section VII, tests are mandatory; this principle inherits without weakening.

*Rationale: plugin code lands in distributions and runs in operator environments. Untested plugins erode trust in the entire default or companion role.*

### III. Manifest Contract Stability

The plugin manifest (`sane-plugin.json` or `[tool.sane.plugin]` in `pyproject.toml` — settled in S0002 ADR) is a contract. Once shipped in v1.0.0, breaking schema changes require a major version bump.

*Rationale: distributions encode plugin manifests into their setup scripts. Breaking the manifest silently breaks every distribution depending on this plugin.*

## Plugin Architecture

**Type**: `core` (fulfills sane-core socket)
**Socket(s) fulfilled**: `refine-socket` (Datamine Refine stage)
**Capability + target adapters pattern**: partial — Foundry is the capability plugin and ships built-in refinement stages (classify / extract / enrich / dedupe / normalize); pluggable refinement targets (e.g., LLM-driven classifiers, ML enrichers) are allowed as adapters but the core pipeline shape is fixed
**Hub-install-only**: no
**Local-first applies**: yes — default refinement runs locally; remote/LLM-backed refinement is opt-in

This plugin's full architectural specification will land via the eventual `/specify` Spec-Kit run; this constitution captures the invariants that any future spec MUST respect.

## Development Workflow & Quality Gates

1. **Branch strategy**: short-lived feature branches off `main` of the sane-plugins monorepo. PRs require green CI + at least one approving review (or Doug's explicit bless when solo).
2. **Commit format**: `YY.MM.NN type(scope): description` per the portfolio convention. Scope = the plugin id (e.g., `chore(foundry): ...`).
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
