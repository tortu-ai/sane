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

# API-Key-Connect Constitution

The constitution for `plugins/api-key-connect/` — the default API-key capability plugin, fulfilling sane-core's connection socket for single-secret providers (PATs, API keys, bearer secrets). Inherits the [Sane Portfolio Constitution](https://github.com/Tortu-Sane/sane-dev/blob/main/_research/Sane_Portfolio_Constitution_260612.md) as the binding baseline; this document adds plugin-specific overlay principles.

## Core Principles

### I. Credential Isolation — Secrets Never Leave the Safe, Never Hit a Log

API keys, PATs, and bearer secrets MUST be stored exclusively via the substrate's `connections/` Fernet-encrypted primitives. The plugin MUST NOT log secret values, fragments, prefixes longer than format-guard requirements, or derived fingerprints at ANY log level — including DEBUG. Error paths MUST redact secret-bearing fields before any logger or telemetry emission. Format validators MAY return shape/length diagnostics without echoing the secret. Secret-handling code MUST NOT serialize secrets to disk outside the substrate's `connections/` perimeter, and MUST NOT include them in exception strings.

*Rationale: API keys are long-lived bearer credentials. A leaked PAT in a log file is a production incident. The credential-isolation invariant must be machine-enforceable in CI, not a human discipline.*

### II. Tests Are the Definition of Done (Non-Negotiable)

Every plugin feature ships with tests. Coverage floor: 80%+ minimum. Per the Sane Portfolio Constitution Section VII, tests are mandatory; this principle inherits without weakening.

*Rationale: plugin code lands in distributions and runs in operator environments. Untested plugins erode trust in the entire default or companion role.*

### III. Manifest Contract Stability

The plugin manifest (`sane-plugin.json` or `[tool.sane.plugin]` in `pyproject.toml` — settled in S0002 ADR) is a contract. Once shipped in v1.0.0, breaking schema changes require a major version bump.

*Rationale: distributions encode plugin manifests into their setup scripts. Breaking the manifest silently breaks every distribution depending on this plugin.*

## Plugin Architecture

**Type**: `core` (fulfills sane-core socket)
**Socket(s) fulfilled**: connection socket — API-key modality (per D12 modality-grouped pattern)
**Capability + target adapters pattern**: yes — capability: API-key validation + format guard + scope check; targets: GitHub PAT, WordPress API key, Stripe secret key, generic API key
**Hub-install-only**: no
**Local-first applies**: yes — API-key entry and validation happen entirely on the operator's machine; no third-party callback required

This plugin's full architectural specification will land via the eventual `/specify` Spec-Kit run; this constitution captures the invariants that any future spec MUST respect.

## Development Workflow & Quality Gates

1. **Branch strategy**: short-lived feature branches off `main` of the sane-plugins monorepo. PRs require green CI + at least one approving review (or Doug's explicit bless when solo).
2. **Commit format**: `YY.MM.NN type(scope): description` per the portfolio convention. Scope = the plugin id (e.g., `chore(api-key-connect): ...`).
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
