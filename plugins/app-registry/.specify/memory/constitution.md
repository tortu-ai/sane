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

# App-Registry Constitution

The constitution for `plugins/app-registry/` — the default app-registry-socket fulfiller, the "phone book" of connected satellite apps in a Sane hub-and-spoke network. Tracks app metadata, manifests fetched from `/.well-known/sane-manifest.json`, capabilities, base URLs, and last health-check timestamps. Inherits the [Sane Portfolio Constitution](https://github.com/Tortu-Sane/sane-dev/blob/main/_research/Sane_Portfolio_Constitution_260612.md) as the binding baseline; this document adds plugin-specific overlay principles.

## Core Principles

### I. Hub-Install-Only, Manifest is the Source of Truth

This plugin MUST load only when `SANE_HUB_ENABLED=true` (per triage D7). Loading in non-hub mode is a configuration error and MUST fail loudly at startup. Registered satellite metadata MUST be derived from the satellite's own `/.well-known/sane-manifest.json` — the registry MUST NOT permit out-of-band edits to capability lists or socket-fulfillment claims that contradict the satellite's manifest. Health-check failures MUST mark the satellite as degraded without removing it from the registry; explicit deregistration is a separate operator action.

*Rationale: the registry is the canonical roster that `plugins/publish/` and `plugins/aggregate/` query. If operators can lie to the registry about satellite capabilities, the entire fan-out + roll-up substrate becomes untrustworthy.*

### II. Tests Are the Definition of Done (Non-Negotiable)

Every plugin feature ships with tests. Coverage floor: 80%+ minimum. Per the Sane Portfolio Constitution Section VII, tests are mandatory; this principle inherits without weakening.

*Rationale: plugin code lands in distributions and runs in operator environments. Untested plugins erode trust in the entire default or companion role.*

### III. Manifest Contract Stability

The plugin manifest (`sane-plugin.json` or `[tool.sane.plugin]` in `pyproject.toml` — settled in S0002 ADR) is a contract. Once shipped in v1.0.0, breaking schema changes require a major version bump.

*Rationale: distributions encode plugin manifests into their setup scripts. Breaking the manifest silently breaks every distribution depending on this plugin.*

## Plugin Architecture

**Type**: `core` (fulfills sane-core socket)
**Socket(s) fulfilled**: `app-registry-socket`
**Capability + target adapters pattern**: no — Registry is a CRUD store + health poller, not a capability+targets shape
**Hub-install-only**: YES — loads only when `SANE_HUB_ENABLED=true`
**Local-first applies**: n/a — hub-side infrastructure; the registry itself lives in the hub's local store, but tracks remote satellites

This plugin's full architectural specification will land via the eventual `/specify` Spec-Kit run; this constitution captures the invariants that any future spec MUST respect.

## Development Workflow & Quality Gates

1. **Branch strategy**: short-lived feature branches off `main` of the sane-plugins monorepo. PRs require green CI + at least one approving review (or Doug's explicit bless when solo).
2. **Commit format**: `YY.MM.NN type(scope): description` per the portfolio convention. Scope = the plugin id (e.g., `chore(app-registry): ...`).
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
