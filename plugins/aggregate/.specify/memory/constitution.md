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

# Aggregate Constitution

The constitution for `plugins/aggregate/` — the default aggregate-socket fulfiller, the hub-side analytics roll-up engine that pulls stats from registered satellites and Tier 3 platforms into one normalized dashboard view. The mirror of `plugins/publish/`. Inherits the [Sane Portfolio Constitution](https://github.com/Tortu-Sane/sane-dev/blob/main/_research/Sane_Portfolio_Constitution_260612.md) as the binding baseline; this document adds plugin-specific overlay principles.

## Core Principles

### I. Hub-Install-Only With Normalized Roll-Up Schema

This plugin MUST load only when `SANE_HUB_ENABLED=true` (per triage D7). Loading in non-hub mode is a configuration error and MUST fail loudly at startup. Per-source stats arrive in heterogeneous shapes (each platform's metrics API differs); Aggregate's job is to NORMALIZE them into one common schema before exposure. The plugin MUST NOT leak per-source quirks into the aggregated view — consumers depend on a single stable schema. Per-source pull failures MUST be isolated and surfaced as partial-data warnings, never as total roll-up failure.

*Rationale: a hub's analytics value comes from comparability across sources. Letting per-source schemas leak into the dashboard turns the roll-up into a glorified pass-through and makes dashboards uninterpretable.*

### II. Tests Are the Definition of Done (Non-Negotiable)

Every plugin feature ships with tests. Coverage floor: 80%+ minimum. Per the Sane Portfolio Constitution Section VII, tests are mandatory; this principle inherits without weakening.

*Rationale: plugin code lands in distributions and runs in operator environments. Untested plugins erode trust in the entire default or companion role.*

### III. Manifest Contract Stability

The plugin manifest (`sane-plugin.json` or `[tool.sane.plugin]` in `pyproject.toml` — settled in S0002 ADR) is a contract. Once shipped in v1.0.0, breaking schema changes require a major version bump.

*Rationale: distributions encode plugin manifests into their setup scripts. Breaking the manifest silently breaks every distribution depending on this plugin.*

## Plugin Architecture

**Type**: `core` (fulfills sane-core socket)
**Socket(s) fulfilled**: `aggregate-socket`
**Capability + target adapters pattern**: no — Aggregate is a pull/normalize engine; per-source stats adapters come from connection plugins and RegisteredApp manifests
**Hub-install-only**: YES — loads only when `SANE_HUB_ENABLED=true`
**Local-first applies**: n/a — hub-side infrastructure; sources may be local or remote

This plugin's full architectural specification will land via the eventual `/specify` Spec-Kit run; this constitution captures the invariants that any future spec MUST respect.

## Development Workflow & Quality Gates

1. **Branch strategy**: short-lived feature branches off `main` of the sane-plugins monorepo. PRs require green CI + at least one approving review (or Doug's explicit bless when solo).
2. **Commit format**: `YY.MM.NN type(scope): description` per the portfolio convention. Scope = the plugin id (e.g., `chore(aggregate): ...`).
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
