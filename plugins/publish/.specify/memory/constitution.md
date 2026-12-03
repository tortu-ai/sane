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

# Publish Constitution

The constitution for `plugins/publish/` — the default publish-socket fulfiller, the hub-side fan-out engine that dispatches content to multiple destinations in parallel via `asyncio.gather`. Inherits the [Sane Portfolio Constitution](https://github.com/Tortu-Sane/sane-dev/blob/main/_research/Sane_Portfolio_Constitution_260612.md) as the binding baseline; this document adds plugin-specific overlay principles.

## Core Principles

### I. Hub-Install-Only With Per-Destination Failure Isolation

This plugin MUST load only when `SANE_HUB_ENABLED=true` (per triage D7). Loading in non-hub mode is a configuration error and MUST fail loudly at startup. The fan-out engine MUST isolate per-destination failures: one slow or failing destination MUST NOT block the others, and per-destination outcomes (success, failure, latency) MUST be recorded individually. Parallel dispatch uses `asyncio.gather(..., return_exceptions=True)` semantics — never `gather` with default propagation that aborts the batch on first error.

*Rationale: a hub's value proposition is reliable fan-out. Single-destination failures cascading into total fan-out failure destroys that promise. The hub-install-only invariant prevents the fan-out engine from accidentally loading in a spoke and breaking unrelated apps.*

### II. Tests Are the Definition of Done (Non-Negotiable)

Every plugin feature ships with tests. Coverage floor: 80%+ minimum. Per the Sane Portfolio Constitution Section VII, tests are mandatory; this principle inherits without weakening.

*Rationale: plugin code lands in distributions and runs in operator environments. Untested plugins erode trust in the entire default or companion role.*

### III. Manifest Contract Stability

The plugin manifest (`sane-plugin.json` or `[tool.sane.plugin]` in `pyproject.toml` — settled in S0002 ADR) is a contract. Once shipped in v1.0.0, breaking schema changes require a major version bump.

*Rationale: distributions encode plugin manifests into their setup scripts. Breaking the manifest silently breaks every distribution depending on this plugin.*

## Plugin Architecture

**Type**: `core` (fulfills sane-core socket)
**Socket(s) fulfilled**: `publish-socket`
**Capability + target adapters pattern**: no — Publish is a fan-out engine, not a capability+targets shape. It dispatches TO target adapters provided by other plugins (e.g., `plugins/blog-publish/` adapters, RegisteredApp satellites)
**Hub-install-only**: YES — loads only when `SANE_HUB_ENABLED=true`
**Local-first applies**: n/a — this is hub-side infrastructure; destinations may be local or remote depending on operator setup

This plugin's full architectural specification will land via the eventual `/specify` Spec-Kit run; this constitution captures the invariants that any future spec MUST respect.

## Development Workflow & Quality Gates

1. **Branch strategy**: short-lived feature branches off `main` of the sane-plugins monorepo. PRs require green CI + at least one approving review (or Doug's explicit bless when solo).
2. **Commit format**: `YY.MM.NN type(scope): description` per the portfolio convention. Scope = the plugin id (e.g., `chore(publish): ...`).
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
