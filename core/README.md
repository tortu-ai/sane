<!-- HEADER:START -->
<table><tbody><tr>
<td width="68" align="center" valign="middle">
<img src="https://raw.githubusercontent.com/Tortu-Sane/sane-core/main/brand/sane-avatar-github-2.png" width="52" height="52" alt="sane-core">
</td>
<td valign="middle"><h1>sane-core</h1></td>
</tr></tbody></table>

---
<!-- HEADER:END -->
<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/sane-avatar-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="brand/sane-avatar-light.svg">
    <img alt="Sane" src="brand/sane-avatar-light.svg" width="180">
  </picture>
</p>

# Sane

**The web-app substrate for 78 Ventures.** Sane is the engine — the stable, opinionated, rationally-considered base that distributions are built upon. Distributions form the operator-facing apps, websites, and SaaS that 78V ships. The substrate does not know or care what derives from it; nothing in this codebase is specific to any one distribution. (See [Built on Sane](#built-on-sane) at the bottom for exemplars.)

> ***A Sane Build.***

**Current release: v0.4.0 (2026-07-04) — the substrate MVP is feature-complete.** Every release to date is a **private** GitHub Release: release-certification (constitution Principle VI) still gates any go-public, so nothing here is publicly installable yet. Consumers need access to the `Tortu-Sane` org.

## The name

**Sane** is the Japanese word *sane* (核) — the pit, kernel, or hard core of a fruit; the seed inside from which new growth comes. Pronounced *sah-neh* if you want the Japanese reading. **But if you want to read it as the English word *sane* (rational, sound, considered) — we won't argue.** Both readings reinforce each other and both are the brand promise: substrates should be rational foundations, not chaotic frameworks-of-the-month. The bilingual double-meaning is the point.

**Canonical URL**: [sane.build](https://sane.build) (primary); sanebuild.com (`.com` redirect to the same).

## Naming history

Sane's name landed after two iterations:

1. **`helm-core`** (original) — substrate named after the product. Implied parent-child coupling: substrate exists *for* helm. Doctrine rejected this.
2. **`anvil-core`** (2026-06-08) — renamed to break the coupling, but `anvil.works` was discovered to be a real Python full-stack framework occupying the same substrate space. Disqualifying namespace collision.
3. **`sane-core`** (2026-06-09) — final. Bilingual Japanese/English read; clean namespace; `sane.build` available as the canonical domain.

The code-level cleanup finished in v0.3.0 (2026-07-03): the contract namespace, env vars, cookies, schema, and ops names were all renamed to `sane-*` as a hard cut (see `CHANGELOG.md`). The old product name now appears in this repo only in history — this section, the changelog, and the exemplar table at the bottom.

The pattern across software is consistent: every healthy substrate→distribution pair has a separately-branded substrate (Linux ≠ RHEL/Ubuntu; React ≠ Next.js; Ruby ≠ Rails; Astro.build sits on its own `.build` domain). Sane joins that pattern.

## The architectural model (substrate → distribution)

The same pattern repeats across the 78V portfolio. A **substrate** (stable engine, hard plumbing) sits underneath a **distribution** (curated, branded, opinionated product layer built on top).

| Substrate | Distribution(s) built on it | Substrate ownership |
|---|---|---|
| **Goose** (external, AAIF) | Genbu | external |
| **Sane** (ours) | 78V product apps, websites, and SaaS | internal |

Boundary between the two stacks: **a Sane distribution embeds Genbu as its agent plugin** at the seam where the operator-facing app needs agent capability.

**The upgrade discipline** — identical for both stacks, regardless of ownership: every distribution **pins** its substrate to a specific version. New substrate versions are a **flagged event**, not an auto-pull. The procedure is `flag → verify → fix → adopt` (per ADR_S0001, Accepted 2026-07-03). No distribution ever auto-pulls a substrate update — including security patches, which use the same procedure with elevated priority. [`sane-cli`](https://github.com/tortu-ai/sane/tree/main/cli) mechanizes the flag and verify phases (`sane upgrade --check` / `sane upgrade`); the pin change itself stays a human edit + commit.

The **only difference between Goose and Sane** is *why* we pin, not how:

- **Goose** (external): pinning is MANDATORY — protects our upstream merge-compatibility. We could not accept the maintainer's fixes if we hacked their code locally.
- **Sane** (internal): pinning is BY CHOICE — we own it, we could edit/roll freely. But we deliberately impose the same discipline because we're **running our own framework like a distribution.** Our own RHEL.

The **Framework repo** is the meta-layer above all of this — ops/governance, homelab management, F-series ADRs, the component registry. **Framework is NOT Sane.** Framework KNOWS ABOUT and MANAGES the components (Sane + Goose+Genbu) as things on the operator's local homelab network. They are governed by Framework; they are not Framework.

## What sane-core provides (as of v0.5.0)

This repo is the **engine**. Distributions consume it via dependency pin (never by copying source). An app bootstraps on the substrate through one factory:

```python
from sane_core.main import create_sane_app

app = create_sane_app(title="My App", description="...", extra_routers=[my_router])
```

| Capability | What it is |
|---|---|
| **Auth** | Session-based login (bcrypt + httpOnly cookies): email + password, Google OAuth, Microsoft OAuth (tenant-configurable), magic-link via Resend; account linking; provider-discovery endpoint (`GET /api/v1/auth/providers`); SSO issuance (RS256 JWT) for satellite apps |
| **Sane App Contract** | The manifest + API spec (`/.well-known/sane-manifest.json`, `/.well-known/sane-public-key`, `/api/v1/sane/*`) that makes any app a first-class citizen of a Sane instance — `docs/APP_CONTRACT.md` |
| **Plugin host + sockets** | Entry-point discovery (`sane.plugins` group) gated by the consuming app's `[tool.sane.plugins]` pin allow-list (installed ≠ active); named/typed/versioned sockets (v1 catalog: `core/publish`, `core/aggregate`); per-plugin crash isolation; `SANE_PLUGINS_DISABLED` opt-out; status surface at `GET /api/v1/plugins`. Built-ins = Design Agent only; the blog target fulfillers are consumed from [sane-plugins](https://github.com/Tortu-Sane/sane-plugins) by pin (`sane-plugin-publish` / `sane-plugin-aggregate`, since 0.5.0) |
| **Connections Hub** | Fernet-encrypted credential storage, delegated tokens |
| **Registry** | Tier 1–3 connection tracking, manifest fetch, health polling |
| **Workspace** | Content editor, multi-destination publisher, analytics aggregator — dispatches through the `core/publish` / `core/aggregate` sockets |
| **Themes** | DB-backed themes, LCH token system, live switching, per-user defaults |
| **Design Agent** | PydanticAI-backed theme + component generator, shipped as a built-in plugin on the same discovery path |
| **Deploy** | Production docker-compose stack + single-droplet runbook ([`DEPLOY.md`](./DEPLOY.md)) with Let's Encrypt TLS and a smoke-test script |

**Pre-1.0 boundary caveat:** Workspace, Content, and the remaining built-in plugin (Design Agent) still ship inline with the substrate; extraction Waves 2–3 (registry/theming, then design-agent/content/workspace) are queued (see `CHANGELOG.md` → Unreleased). Wave 1 landed in 0.5.0: the blog target fulfillers now live in `sane-plugins/` and are consumed back by pin. Consume the substrate primitives and expect module boundaries to keep shifting until 1.0 — absorb releases via `flag → verify → fix → adopt`, never by tracking `main`.

**Dev-setup note (0.5.0):** sane-core's dev environment expects a **sibling `sane-plugins` checkout** (`<parent>/sane-core` + `<parent>/sane-plugins`) — `backend/pyproject.toml` resolves `sane-plugin-publish` / `sane-plugin-aggregate` editable via `[tool.uv.sources]` path entries and pins them in `[tool.sane.plugins]`. Always sync with **default dependency groups** (`uv sync` — the `dev` + `plugins` groups are default): installing without the `plugins` group while the pin table names them is a hard `plugin.missing` boot failure.

## Releases

All releases are **private** GitHub Releases (wheel + sdist attached); release-certification per constitution Principle VI gates any go-public. Full detail in [`CHANGELOG.md`](./CHANGELOG.md); per-release adoption notes for consumers live in [`sane-dev/upgrades/`](https://github.com/Tortu-Sane/sane-dev/tree/main/upgrades).

| Version | Date | One-liner |
|---|---|---|
| [0.1.0](./CHANGELOG.md#010--2026-06-12) | 2026-06-12 | First tagged release: `create_sane_app()` factory, `sane-core` packaging, release workflow; all four build phases functionally complete |
| [0.2.0](./CHANGELOG.md#020--2026-07-03) | 2026-07-03 | Auth providers (Google + Microsoft OAuth, magic link, account linking) + DigitalOcean-droplet deployment MVP |
| [0.3.0](./CHANGELOG.md#030--2026-07-03) | 2026-07-03 | Substrate purity: the Helm App Contract becomes the **Sane App Contract** as a hard cut; every product-flavored identifier renamed |
| [0.4.0](./CHANGELOG.md#040--2026-07-04) | 2026-07-04 | Plugin host + socket registry; substrate MVP feature-complete |
| [0.5.0](./CHANGELOG.md#050--2026-07-04) | 2026-07-04 | **BREAKING**: Extraction Wave 1 — blog target fulfillers leave the tree for `sane-plugins` (`sane-plugin-publish` / `sane-plugin-aggregate`); plugin ids `blog-targets` → `publish` + `aggregate`; apps add pins to keep blog publishing |

**Test facts (v0.4.0):** 492 backend tests passing, 95% coverage. Auth module coverage is held at 100% in CI. (Stated as text on purpose — no badge theater.)

## Charter & canon

This repo carries a per-repo charter: [`charter/sane-core-definition.yaml`](./charter/sane-core-definition.yaml) (ratified 2026-07-04) holds the machine-actionable project variables and is sacrosanct for machine facts. The narrative constitution ([`.specify/memory/constitution.md`](./.specify/memory/constitution.md), v1.1.0) derives from the **Tortu Root Constitution** — tortu-brain `core-constitution.md` v2.2.0, pinned by exact tag via the charter's `derived_from` — and records only what is sane-core-specific, including the one recorded deviation (comms transport per ADR_S0014).

## Stack

**Backend:** FastAPI 0.115+ · Python 3.11 / 3.12 · Pydantic v2 · SQLAlchemy 2.0 async · Alembic · uv · ruff
**Frontend:** Next.js 16 (App Router) · React 19 · TypeScript strict · Tailwind 4 · shadcn/ui · Zustand · React Query · pnpm
**Storage:** PostgreSQL (dev, tests and prod) · Fernet-encrypted secrets
**Deploy:** Docker + docker-compose · nginx · self-hosted
**AI:** PydanticAI with provider abstraction (anthropic / openai / ollama via `SANE_MODEL_PROVIDER` / `SANE_MODEL_NAME`)

## The Sane ecosystem (substrate side)

| Repo | Purpose |
|---|---|
| **[Tortu-Sane/sane-core](https://github.com/Tortu-Sane/sane-core)** | This repo. The engine. Consumed by distributions via pin. |
| [cli/](https://github.com/tortu-ai/sane/tree/main/cli) | sane-cli, the `sane` command — `init` / `boot` / `upgrade` / `doctor`. Scaffolds pin sane-core 0.4.0. |
| [Tortu-Sane/sane-plugins](https://github.com/Tortu-Sane/sane-plugins) | Plugin monorepo. Each plugin at `sp-<id>/` at the top level. Pins sane-core like any other consumer. |
| [Tortu-Sane/sane-dev](https://github.com/Tortu-Sane/sane-dev) | ADRs, design docs, plans, upgrade notes (`upgrades/`), MVP readiness assessment. Non-functional. |

Distributions built on Sane live in their own org (`Tortu-Apps/` and others). See [Built on Sane](#built-on-sane) at the bottom.

## Getting started

Three entry paths, depending on what you're doing:

1. **Build something new on Sane** → [`docs/BUILDING_ON_SANE.md`](./docs/BUILDING_ON_SANE.md). Install `sane-cli`, answer two prompts, get a booting, doctor-clean, pinned app.
2. **Move an existing codebase onto Sane** → [`docs/REFACTORING_ONTO_SANE.md`](./docs/REFACTORING_ONTO_SANE.md). Scaffold fresh with `sane init`, migrate selectively into it — never retrofit a pin onto an old tree.
3. **Hack on sane-core itself** → clone and boot the substrate directly:

```bash
git clone https://github.com/Tortu-Sane/sane-core.git
cd sane-core
cp .env.example .env
# keep secrets in .env (generate SECRET_KEY and CONNECTIONS_MASTER_KEY per the
# comments there) or set SECRETS_PROVIDER=1password to fetch them from 1Password
./scripts/dev.sh
```

Open `http://localhost:3000` → register → log in → dashboard. Full walkthrough: [`docs/SETUP.md`](./docs/SETUP.md).

## Deploy

To put a Sane stack behind a real URL on a DigitalOcean Droplet (or any Ubuntu host with Docker), follow the runbook in [`DEPLOY.md`](./DEPLOY.md). It walks from "fresh DO account" to `https://<DOMAIN>` with Google OAuth + magic-link + password auth working end-to-end. Single-host, container-managed TLS, single uvicorn worker — the deployment MVP shape. Multi-host, managed Postgres, and CDN-fronted TLS are future-release questions.

## Guides

| Guide | Purpose |
|---|---|
| [`docs/BUILDING_ON_SANE.md`](./docs/BUILDING_ON_SANE.md) | Build a new app on the substrate with `sane init` |
| [`docs/REFACTORING_ONTO_SANE.md`](./docs/REFACTORING_ONTO_SANE.md) | Move an existing codebase onto the base |
| [`DEPLOY.md`](./DEPLOY.md) | Droplet deployment runbook (DO / Ubuntu + Docker) |
| [`docs/BACKUPS.md`](./docs/BACKUPS.md) | Daily restic backups of the database and uploads, the restore test, recovery |

Reference docs in this repo:

| Doc | Purpose |
|---|---|
| [`docs/SETUP.md`](./docs/SETUP.md) | Local dev setup for sane-core itself |
| [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md) | Condensed architecture overview (tiers, modules, plugin host) |
| [`docs/APP_CONTRACT.md`](./docs/APP_CONTRACT.md) | Sane App Contract (manifest + API spec) for connecting apps |
| [`docs/SECURITY.md`](./docs/SECURITY.md) | Security baseline + threat model |
| [`docs/ACCESSIBILITY.md`](./docs/ACCESSIBILITY.md) | WCAG 2.1 AA gate: what axe checks and how to run it |
| [`docs/PLUGIN_DEV.md`](./docs/PLUGIN_DEV.md) | How to build a plugin |
| [`docs/JOBS.md`](./docs/JOBS.md) | Background jobs and periodic tasks (procrastinate) and the worker |
| [`docs/DEMO.md`](./docs/DEMO.md) | Demo mode: a demo site on the app's own code, with fake data that resets itself |
| `CLAUDE.md` / `AGENTS.md` | AI development context; agent roster and handoff protocol |

External reference library:

| Doc | Purpose |
|---|---|
| [sane-dev/design/](https://github.com/Tortu-Sane/sane-dev/tree/main/design) | Architecture source of truth |
| [sane-dev/adr/](https://github.com/Tortu-Sane/sane-dev/tree/main/adr) | Architecture Decision Records (S-series; H-series historical) |
| [sane-dev/upgrades/](https://github.com/Tortu-Sane/sane-dev/tree/main/upgrades) | Per-release adoption notes for consumers (the flag→verify→fix→adopt inputs) |
| [sane-dev/plans/](https://github.com/Tortu-Sane/sane-dev/tree/main/plans) | Active engineering plans |
| [sane-dev/specs/forged-on-sane-footer.md](https://github.com/Tortu-Sane/sane-dev/blob/main/specs/forged-on-sane-footer.md) | "A Sane Build" footer credit spec |

## ADR-prefix convention

ADRs live in [`sane-dev/adr/`](https://github.com/Tortu-Sane/sane-dev/tree/main/adr):

- **Substrate-level decisions** (Sane architecture, packaging, release, plugin API surface) → **`S-`** prefix (S0001 versioning/upgrade discipline, S0002 sane-cli CLI, S0003/S0004 sockets, S0013 plugin host, S0014 comms record, S0015 contract rename, …).
- **Product-level decisions** (specific to a single distribution) → the distribution's own prefix, in its own repos.
- **Cross-venture decisions** → **`F-`** prefix in `78V-Framework/docs/decisions/`.

The oldest ADRs carry an `H-` prefix from the era when the planning repo was the product's dev repo; H0001–H0009 are a historical snapshot and are not being renumbered.

## For an agent reading this cold

If you're an agent (a distribution's product agent, a future Sane contributor, an external researcher) reading this to figure out what's safe to assume:

- **DO assume** the doctrine in this README is the binding architectural model. Anything you write against Sane should respect substrate→distribution discipline and Framework-is-meta-layer.
- **DO assume** the release machinery is real: semver per ADR_S0001, private GitHub Releases with wheels, `flag → verify → fix → adopt` for consumers, per-release notes in `sane-dev/upgrades/`.
- **DO assume** `sane-cli` v0.1.0 is the canonical way to start a Sane app (`sane init`). Hand-rolled scaffolds are doctrine violations.
- **DO NOT assume** current source-code organization is final — Workspace/Content/built-in-plugin extraction is pending, pre-1.0 MINOR releases may carry BREAKING changes (ADR_S0001).
- **DO NOT assume** public availability — every release is private until release-certification passes.
- **READ NEXT**: [`CHANGELOG.md`](./CHANGELOG.md) for the release arc; [sane-dev/adr/](https://github.com/Tortu-Sane/sane-dev/tree/main/adr) for accepted decisions; [sane-dev/upgrades/](https://github.com/Tortu-Sane/sane-dev/tree/main/upgrades) for what each release means to a consumer.

## Built on Sane

Want to see what people are building with Sane? Here are the distributions in active development:

| Distribution | What it is | Repo |
|---|---|---|
| **Helm** | An operator-facing main control app — a worksurface for managing your entire digital portfolio (websites, apps, content, credentials, analytics, AI agents). One login. Everything in reach. | [Tortu-Apps/helm](https://github.com/Tortu-Apps/helm) |
| **CareerForge** | A personal career intelligence system — atomizes a human's professional history into structured lens-independent records, generates audience-specific framings, composes tailored resumes and outreach on demand. | [Tortu-Apps/careerforge](https://github.com/Tortu-Apps/careerforge) |
| *(Coming)* | Future websites, SaaS, and operator apps as the 78V portfolio grows. Each scaffolded from `sane-cli`, each pinned to a specific `sane-core` release. | — |

If you've built something on Sane and want it listed here, open an issue.

## License

Apache License 2.0 — see `LICENSE` and `NOTICE`.

---

*Last updated: 2026-07-04 with the v0.4.0 plugin-host release (substrate MVP feature-complete), the charter/canon derivation (tortu-brain core-constitution v2.2.0), and the Building-on-Sane / Refactoring-onto-Sane guides. Renamed 2026-06-10 (final, after the brief helm-core → anvil-core → sane-core arc) with the canonical tagline **A Sane Build**, the Sane avatar set, and the Built on Sane showcase footer. Built by Tortu.*
<!-- FOOTER:START -->
<!--
  repo-footer HTML template
  This file is the reference source. The generator (src/generate.ts) uses
  this structure — edit here to change the layout for all repos.

  Tokens replaced at generation time:
    sane-core       — repository name
    The web-app substrate for 78 Ventures     — one-line description from registry
    https://raw.githubusercontent.com/Tortu-Sane/sane-core/main/brand/sane-avatar-github-2.png        — resolved image URL (static.tortu.ai or custom)
    sane-core        — alt text for logo image
              — rendered <kbd> string, e.g. <kbd>MIT</kbd> &nbsp; <kbd>TypeScript</kbd>
     &nbsp;·&nbsp; ❌ CI failing       — " &nbsp;·&nbsp; ✅ CI passing" or "" if ci_badge: false
             — " &nbsp;·&nbsp; v1.2.3" or "" if version_badge: false
    Tortu Sane        — display name of owning org
    https://github.com/Tortu-Sane         — GitHub URL of owning org
-->
<br>

<table width="100%"><tbody><tr>
<td rowspan="3" width="68" align="center" valign="middle">
<img src="https://raw.githubusercontent.com/Tortu-Sane/sane-core/main/brand/sane-avatar-github-2.png" width="52" height="52" alt="sane-core">
</td>
<td><strong>sane-core</strong> &nbsp;·&nbsp; The web-app substrate for 78 Ventures</td>
</tr><tr>
<td> &nbsp;·&nbsp; ✅ CI passing</td>
</tr><tr>
<td><sub>Part of <a href="https://github.com/Tortu-Sane">Tortu Sane</a> &nbsp;·&nbsp; <a href="https://tortu.ai">tortu.ai</a></sub></td>
</tr></tbody></table>
<!-- FOOTER:END -->
