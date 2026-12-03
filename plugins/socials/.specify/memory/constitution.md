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

# Socials Constitution

The constitution for `plugins/socials/` — a social media lifecycle management plugin migrated from `78V-socials` (2026-06-10). Currently incubation; greenfield architectural shape pending. Inherits the [Sane Portfolio Constitution](https://github.com/Tortu-Sane/sane-dev/blob/main/_research/Sane_Portfolio_Constitution_260612.md) as the binding baseline; this document adds plugin-specific overlay principles.

## Core Principles

### I. Scope Concretization Required Before Architectural Commitments — TBD

This plugin's architectural overlay is intentionally minimal at v1.0.0 because the plugin's scope has not yet concretized. Once Doug locks the plugin's role (likely a publish-side capability plugin for social platforms following the D10 modality-grouped pattern), this principle will be replaced with a concrete invariant set (target-adapter shape, credential reuse from connect plugins, rate-limit handling, content-mode separation between scheduled posts and reactive engagement). Until then, contributions MUST treat the substrate's portfolio constitution as the binding contract and AVOID locking in architectural shapes that would constrain the eventual /specify run.

*Rationale: pre-locking architecture for an undefined plugin scope creates technical debt that costs more to unwind than the constitution costs to author. The honest move is to surface the TBD state until D-series triage clarifies the plugin's role.*

### II. Tests Are the Definition of Done (Non-Negotiable)

Every plugin feature ships with tests. Coverage floor: 80%+ minimum. Per the Sane Portfolio Constitution Section VII, tests are mandatory; this principle inherits without weakening.

*Rationale: plugin code lands in distributions and runs in operator environments. Untested plugins erode trust in the entire default or companion role.*

### III. Manifest Contract Stability

The plugin manifest (`sane-plugin.json` or `[tool.sane.plugin]` in `pyproject.toml` — settled in S0002 ADR) is a contract. Once shipped in v1.0.0, breaking schema changes require a major version bump.

*Rationale: distributions encode plugin manifests into their setup scripts. Breaking the manifest silently breaks every distribution depending on this plugin.*

## Plugin Architecture

**Type**: `companion` (opt-in alongside core)
**Socket(s) fulfilled**: TBD — likely provides social-platform target adapters consumed by `plugins/publish/` once scope concretizes
**Capability + target adapters pattern**: likely yes — capability: social platform lifecycle; targets: TBD (X, Bluesky, Mastodon, LinkedIn, etc. are candidates)
**Hub-install-only**: no
**Local-first applies**: partial — drafting/queuing can happen locally; publish reaches remote platforms by definition

This plugin's full architectural specification will land via the eventual `/specify` Spec-Kit run; this constitution captures the invariants that any future spec MUST respect. The pre-Sane `initial_idea.md` inside this folder is preserved unmodified as design input.

## Development Workflow & Quality Gates

1. **Branch strategy**: short-lived feature branches off `main` of the sane-plugins monorepo. PRs require green CI + at least one approving review (or Doug's explicit bless when solo).
2. **Commit format**: `YY.MM.NN type(scope): description` per the portfolio convention. Scope = the plugin id (e.g., `chore(socials): ...`).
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
