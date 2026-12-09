---
title: Sane App Constitution
status: BASELINE — scaffolded by sane-cli; input for `/constitution` in this repo
scope: Shared engineering baseline for an app built on the Sane substrate
authority: this project's maintainers
---

# Sane App Constitution

The foundational principles for an app built on Sane. `sane init` installs this as the app's starting **constitution**. Run `/constitution` to adopt it: keep what fits, and add the app's own principles on top. Additions should build on this baseline rather than contradict it; where the app needs to depart from a rule, record the departure and the reason (Section XI).

**Charter.** The app's machine-actionable variables (`design_review`, `delivery`, `autonomy_default`, compliance targets and the rest) live in `charter/<app>-definition.yaml`. That file is the authoritative source for those values; this document is narrative and defers to it.

---

## I. The substrate→distribution doctrine

**Principle**: Sane uses a substrate→distribution pattern. A stable engine (the substrate) sits underneath curated, opinionated products (distributions, such as this app) built on top.

**Rules**:

1. **Substrate** (`sane-core`): provides primitives + sockets only. No product opinions, no operator-facing UX, no distribution-specific schemas.
2. **Distribution** (any product built atop the substrate): consumes the substrate via a pinned version in its manifest. **Never copies substrate source.** Never reaches across the boundary to mutate substrate internals.
3. **Plugins** (`plugins/<id>/`, one folder each; the manifest says default or companion): extend substrate behavior at well-defined sockets, OR add companion value alongside the substrate. Plugins pin the substrate like any other consumer.
4. **No auto-pulls.** Every substrate update is a flagged event for downstream consumers. Procedure: **flag → verify → fix → adopt.** Security patches use the same procedure with elevated priority.
5. **Sane App Contract** preserves the `/api/v1/sane/*` URL prefix and `/.well-known/sane-manifest.json` endpoints as the canonical satellite-app protocol across substrate releases.

---

## II. Local-first principle

**Principle**: Sane is local-first. The default behavior keeps data on the operator's own hardware. Cloud and managed services are opt-in with clear value-prop trade-offs.

**Rules**:

1. **Defaults steer toward local.** Every binary choice in capability-plugin setup flows (local vs cloud, self-hosted vs managed, free vs paid) defaults to the local/free/self-hosted option.
2. **Value-prop one-liners.** Every binary choice in install/setup flows includes a one-line value statement per option. Example: *"Local (recommended for privacy + security): your data stays on your machine, no third parties. Cloud (recommended for scale + frontier model access): higher quality models, faster responses, requires trust in a provider."*
3. **No silent cloud fallbacks.** A misconfigured local instance does not auto-fall-back to cloud. The operator chooses.
4. **Sensitive data does not leave the operator's perimeter by default.** Cloud usage is per-operator opt-in for that specific provider.

---

## III. Sockets + opinionated default plugins

**Principle**: sane-core defines named **extension sockets** (Protocol/ABC contracts). Each socket has a **default plugin** that fulfills it. Alternative plugins can replace the default at any time — same socket, different implementation.

**Rules**:

1. **Substrate defines contracts; plugins implement them.** Substrate code never imports plugin code directly; it goes through the socket abstraction.
2. **One default plugin per socket.** The substrate ships an opinionated default that handles most expected use cases. Alternatives replace, not stack.
3. **Discovery via manifest.** Plugins declare which socket(s) they fulfill in their manifest. The substrate scans at startup.
4. **Dev server at `<prefix>.localhost`.** Every app runs locally at its own `<prefix>.localhost` hostname (HTTPS when mkcert is available), so several apps can run side by side.
5. **Sockets in scope**: network topology (hub-and-spoke default), theming + theme generation, LLM provider abstraction, Datamine acquire/refine/produce + storage cross-cutting, dashboard/workspace/content widget registration, hub-side services (publish, aggregate, app-registry — hub-install-only).

---

## IV. Capability plugins with target adapters

**Principle**: Where multiple specific implementations share a common interface (e.g., several blog platforms, OAuth providers, LLM providers), the canonical pattern is **one capability plugin** with **multiple target adapters internally** — NOT one plugin per implementation.

**Rules**:

1. **One install per capability.** A user installs `blog-publish` once and picks Ghost + Medium + WordPress within it.
2. **Manifest declares available targets.** The plugin's manifest lists target adapters with metadata (name, description, requirements). The UI presents the choice.
3. **Targets share code where possible.** A common publishing fan-out pattern, OAuth client base, etc., lives in the plugin's shared module; each target adapter is a thin extension.
4. **Don't sprawl.** Resist spinning off "lightweight" single-platform plugins; new platforms join existing capability plugins as new target adapters.
5. **Local + cloud target separation.** Capability plugins that span local and cloud MUST present the local-vs-cloud choice first (per Section II), then narrow to a specific target.

---

## V. Hub-and-spoke as the canonical network topology

**Principle**: The default Sane network topology is hub-and-spoke. The Topology contract is a minimal swap-out point so future plugins can offer alternative topologies (mesh, p2p, directory) without modifying the substrate.

**Rules**:

1. **Default: hub-and-spoke.** The substrate ships a hub-and-spoke topology as the canonical implementation.
2. **Hub services are default plugins** (publish, aggregate, app-registry). Hub-install-only — only loaded when `SANE_HUB_ENABLED=true`.
3. **One hub per network.** Advisory enforcement at startup (warn if config says "I am hub"); every app is a spoke by default.
4. **Spoke discovery: config-driven.** Spokes find their hub via the `SANE_HUB_URL` env var.

---

## VI. Naming conventions

**Principle**: Names follow consistent patterns to keep the ecosystem readable.

**Rules**:

1. **Repos** use lowercase with hyphens, named for the product.
2. **Folder structure**: `plugins/<plugin-id>/`, one flat folder per plugin; its manifest says whether it is a default (fills a socket) or a companion.
3. **Function names use verb_subject form**: `create_sane_app()`, `acquire()`, `refine()`, `produce()`, `register_plugin()`. A bare verb is OK when the subject is unambiguous from caller context.
4. **Datamine pipeline naming**: umbrella = `Datamine`; stages = `Acquire` / `Refine` / `Produce` (verbs); default plugins = `Quarry` / `Foundry` / `Factory`; cross-cutting = `Storage`.
5. **LLM provider plugin**: `Lumen`.
6. **Environment variables**: `SANE_*` prefix for substrate vars (model configuration is `SANE_MODEL_*`); app-specific vars use the app's own prefix, uppercased (e.g., `DEMO_*` for an app scaffolded with prefix `demo`). App-prefixed aliases for substrate vars are not supported.

---

## VII. Tests are mandatory

**Principle**: No code ships without tests. Tests are written alongside implementation, not after.

**Rules**:

1. **Unit tests** for individual functions, classes, schemas.
2. **Integration tests** for API endpoints, plugin loading, socket fulfillment.
3. **E2E tests** for critical user flows.
4. **Coverage gates**: auth modules must be 100%; set the app's other gates explicitly and keep them.
5. **CI must be green before merge.** Backend, frontend (lint + build), security audits. False-negative CI signals erode trust.
6. **No silent skips.** If a test is intentionally skipped, the skip reason is documented in code.

---

## VIII. Secrets, security, and privacy

**Principle**: Secrets never live in code or version control. Operator data privacy is a first-class concern.

**Rules**:

1. **No hardcoded secrets.** API keys, tokens and passwords come from environment variables or a secret manager (`.env`, git-ignored, or a password manager through `scripts/with-secrets.sh`). Validated at startup; missing required secrets fail loudly, not silently.
2. **Encrypt stored credentials** (Fernet, master key from the environment). Never log credentials.
3. **SSO via RS256 JWT**, short expiry. Public key endpoint at `/.well-known/sane-public-key` (per the Sane App Contract).
4. **Delegated tokens**: time-limited, scoped to a specific connection + requesting app. Log the event, not the token.
5. **Strict per-tenant data isolation** for any multi-tenant system. Cross-tenant reads are forbidden by design; verified by tests.
6. **Least access to personal data.** Integrations touch only the accounts and mailboxes provisioned for the app, never a person's own inbox by default.
7. **Pin external dependencies**; run `pip-audit` / `pnpm audit` in CI; address HIGH/CRITICAL before merge.

---

## IX. Migration discipline (Alembic)

**Principle**: Schema changes are tracked as discrete, ordered migrations.

**Rules**:

1. **Linear history** for each component's own schemas.
2. **Substrate migrations ship with the substrate**; the app owns only its own migrations and absorbs substrate changes on upgrade (Section X).
3. **Plugin migrations**: linear within each plugin's own history; no shared history with the substrate.
4. **Alembic from commit 1**. No manual schema management. UUID primary keys on all models. `updated_at` on all tables, auto-updated.
5. **Migrations are immutable once shipped.** Corrections happen via new migrations, not by editing past ones.

---

## X. Upgrade discipline

**Principle**: Substrate versions are deliberate adoption events for apps. No silent updates.

**Rules**:

1. **Pin the substrate by version** in the app's manifest (`backend/pyproject.toml`, `[tool.sane]`).
2. **Flag → verify → fix → adopt** for every new substrate release (`sane upgrade` runs the first two):
   - **Flag**: the app sees "new sane-core available" with the changelog delta
   - **Verify**: the app runs its tests against the new version in isolation
   - **Fix**: the app patches any breakage caused by the upgrade (or the substrate release is corrected and re-flagged)
   - **Adopt**: the app bumps the pin, redeploys, and records the bump
3. **No auto-pulls.** Including for security patches — patches use the same procedure with elevated priority.

---

## XI. Documentation and decision discipline

**Principle**: Architectural decisions are captured in ADRs. Day-to-day plans land in Spec-Kit-driven specs. No undocumented design choices.

**Rules**:

1. **ADRs in the repo** (e.g. `docs/adr/`), numbered, one decision each, with context, decision and consequences.
2. **Specs** live in the repo's `.specify/` directory. The `/specify → /plan → /tasks → /implement` flow is the canonical path for new features.
3. **READMEs are the canonical pre-spec reference.** Every plugin folder and every app has a README that explains what the thing is in plain language. Specs add structure; READMEs stay human-first.
4. **CHANGELOG.md** at every consumable artifact's root (Keep-a-Changelog format).

---

## XII. The "configuration not architecture" stance

**Principle**: The Sane architecture is settled. Building an app is configuration and domain work on top of it, not re-invention of its layers.

**Rules**:

1. **No new architectural patterns without an ADR.** The patterns in use: substrate→distribution, sockets + default plugins, capability plugins with target adapters, hub-and-spoke topology, local-first, verb_subject naming. Anything new is an explicit ADR with a written rationale and review.
2. **Refactoring is allowed; reinventing is not.** Move code between layers as the decisions above say; don't redesign the layers themselves.
3. **YAGNI applies hard.** No speculative abstractions, no "future-proof" indirection layers.

---

## XIII. Branding and identity

**Principle**: Each app carries its own brand. The substrate brand (Sane) is distinct from each app's brand.

**Rules**:

1. **Substrate brand**: `Sane`, tagline `A Sane Build`.
2. **App brands** stay distinct: each app's metaphor, naming and identity are its own. Don't bleed the substrate brand into app UX or vice versa.
3. **"A Sane Build" footer credit** is the canonical attribution pattern. Default-on; an app may turn it off.

---

## XIV. Repository structure

**Principle**: The substrate and the app live in separate repositories, joined only by a pinned version.

**Rules**:

1. **Upstream**: sane-core, sane-cli and the first-party plugins live in the Sane monorepo (https://github.com/tortu-community/sane), released under per-component tags (`core/vX.Y.Z` for sane-core).
2. **This app** lives in its own repository and depends on sane-core by pinned tag (Section X). It never vendors substrate source (Section I).
3. **Governance stays at the repo root**: `charter/`, `.specify/`, `docs/`, `README.md`, `CHANGELOG.md`, `LICENSE`, `NOTICE`.

---

## XV. License

**Principle**: The scaffold is licensed under the **Apache License 2.0**; `sane init` writes `LICENSE` (Apache-2.0) and `NOTICE` at the app root.

**Rules**:

1. **Apache-2.0 by default.** The app's own code may be relicensed by its maintainers; if so, replace `LICENSE` and update `NOTICE` and the README in the same change.
2. **Keep third-party notices.** Code taken from other projects keeps its license and attribution in `NOTICE`.

---

## Acceptance

This constitution is the baseline for this app from its first commit. The app adds its own constitutional sections on top; changes to the rules above are recorded as an ADR with rationale and review, and disputes are settled by the project's maintainers.
