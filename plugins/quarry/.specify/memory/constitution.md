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

# Quarry Constitution

The constitution for `plugins/quarry/` — the default Acquire-stage plugin in the Datamine pipeline (Acquire → Refine → Produce), responsible for connecting to configured sources and pulling raw material in without transformation. Inherits the [Sane Portfolio Constitution](https://github.com/Tortu-Sane/sane-dev/blob/main/_research/Sane_Portfolio_Constitution_260612.md) as the binding baseline; this document adds plugin-specific overlay principles.

## Core Principles

### I. Acquire-Stage Discipline — Raw In, Raw Out

Quarry pulls raw resources from sources and hands them off untouched. It MUST NOT enrich, normalize, classify, dedupe, or otherwise transform what it receives — those responsibilities belong to `plugins/foundry/` (Refine stage). Quarry's source-adapter contract is the canonical `connect / poll / fetch / health` shape inherited from ADR_H0005 Layer 1. Adapters MAY annotate provenance metadata (source id, fetched-at, raw-blob hash) but MUST NOT alter payload bytes.

*Rationale: bleeding refinement logic into the Acquire stage destroys the Datamine pipeline's separation of concerns and makes refinement non-replaceable.*

### II. Tests Are the Definition of Done (Non-Negotiable)

Every plugin feature ships with tests. Coverage floor: 80%+ minimum. Per the Sane Portfolio Constitution Section VII, tests are mandatory; this principle inherits without weakening.

*Rationale: plugin code lands in distributions and runs in operator environments. Untested plugins erode trust in the entire default or companion role.*

### III. Manifest Contract Stability

The plugin manifest (`sane-plugin.json` or `[tool.sane.plugin]` in `pyproject.toml` — settled in S0002 ADR) is a contract. Once shipped in v1.0.0, breaking schema changes require a major version bump.

*Rationale: distributions encode plugin manifests into their setup scripts. Breaking the manifest silently breaks every distribution depending on this plugin.*

## Plugin Architecture

**Type**: `core` (fulfills sane-core socket)
**Socket(s) fulfilled**: `acquire-socket` (Datamine Acquire stage)
**Capability + target adapters pattern**: yes — Quarry is the capability plugin; per-source connectors (mail, file, web, API, etc.) are target adapters implementing `connect / poll / fetch / health`
**Hub-install-only**: no
**Local-first applies**: yes — local sources (filesystem, IMAP-to-local, etc.) are first-class; cloud sources are opt-in

This plugin's full architectural specification will land via the eventual `/specify` Spec-Kit run; this constitution captures the invariants that any future spec MUST respect.

## Development Workflow & Quality Gates

1. **Branch strategy**: short-lived feature branches off `main` of the sane-plugins monorepo. PRs require green CI + at least one approving review (or Doug's explicit bless when solo).
2. **Commit format**: `YY.MM.NN type(scope): description` per the portfolio convention. Scope = the plugin id (e.g., `chore(quarry): ...`).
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
