# sane

**A sound base for small web apps.** Sane gives every app the same tested
plumbing: sign-in, groups and roles, plugins, a public demo mode and
security checks. Each app writes only what makes it different.

**Website:** [sane.build](https://sane.build) · **Live demo:** [demo.sane.build](https://demo.sane.build)

Sane is early: sane-core 1.1 is in alpha. Two apps already run on it,
[Bugout](https://github.com/dougdaulton/bugout) and
[Stax](https://github.com/dougdaulton/stax).

## What an app gets

- **Sign-in:** email and password, Google, Microsoft and magic links;
  server-side sessions; two-step sign-in required for admins.
- **Groups and roles:** every row belongs to a group and every read goes
  through one scoped query. Admin, member and viewer roles, plus an app's own.
- **Plugins:** optional features, switched on per app.
- **Demo mode:** one setting (`DEMO=true`) turns a copy of the app into a
  public demo with fake data that resets itself
  ([`core/docs/DEMO.md`](core/docs/DEMO.md)).
- **Security and accessibility gates in CI:** gitleaks, Semgrep, pip-audit,
  pnpm audit, Trivy image scans, ZAP, tenant-isolation tests and axe at
  WCAG 2.1 AA ([`core/docs/SECURITY.md`](core/docs/SECURITY.md),
  [`core/docs/ASVS_L1.md`](core/docs/ASVS_L1.md)).
- **Encrypted connections, background jobs, translations** (English, Spanish,
  French) and an audit log.

A Python backend (FastAPI, SQLAlchemy 2, Postgres) owns the logic; a Next.js
frontend draws the screens. An app lists sane-core as a pinned dependency,
the way it lists FastAPI, and moves to a new version on purpose.

## Quickstart

You need Python 3.11 or 3.12, [uv](https://docs.astral.sh/uv/), Node (LTS),
pnpm, git and Docker (for Postgres).

```bash
uv tool install "git+https://github.com/tortu-ai/sane#subdirectory=cli"
sane init my-app      # asks for an app prefix, a hostname and where secrets live
cd my-app
scripts/dev.sh        # Postgres in Docker, API on :8000, screens on :3000
sane doctor           # checks the app is healthy and pinned
```

The full walk-through is [`core/docs/BUILDING_ON_SANE.md`](core/docs/BUILDING_ON_SANE.md).
To move an existing app onto Sane, read
[`core/docs/REFACTORING_ONTO_SANE.md`](core/docs/REFACTORING_ONTO_SANE.md).
To work on Sane itself, read [`core/docs/SETUP.md`](core/docs/SETUP.md).

## What's in this repo

| folder     | package   | what it is                                                     |
|------------|-----------|----------------------------------------------------------------|
| `core/`    | sane-core | the runtime every Sane app installs; `core/backend/sane_core` (Python) + `core/frontend` (Next.js) |
| `cli/`     | sane-cli  | the `sane` command: `sane init`, `sane boot`, `sane doctor`, `sane upgrade`, `sane set-hostname`, `sane new-plugin` |
| `plugins/` | sane-plugin-&lt;id&gt; | optional plugins, one folder each (`plugins/<id>/`)          |
| `site/`    | —         | the [sane.build](https://sane.build) page                      |
| `docs/`    | —         | docs for Sane as a whole                                       |

Where the code came from is in [`docs/HISTORY.md`](docs/HISTORY.md).
Security reports: see [`SECURITY.md`](SECURITY.md). Licence: Apache-2.0
([`LICENSE`](LICENSE), [`NOTICE`](NOTICE)).
Credits for the open-source work Sane builds on: [`docs/PRIOR_ART.md`](docs/PRIOR_ART.md).

## Words

- **Sane** is the platform as a whole.
- **sane-core** is the runtime library. "core" means sane-core and nothing else.
- **sane-cli** is the package that installs the `sane` command.
- An app's own business logic lives in its **domain** folder
  (`backend/app/domain/`), never in a folder called `core`.

An app never contains a copy of Sane. It lists sane-core as a pinned
dependency, the way it lists FastAPI.

## For contributors

`core/` is not a Python package at its root; the package is `core/backend`
and there is a JS frontend beside it.

`cli/` was `base/` (the `sane-base` package) until December 2026. The separate
`boot/` package (`sane-boot`) was folded into it as `sane boot`, and the
docs-only operator-CLI stub that used to sit in `cli/` was dropped; operator
commands (admin roles, tokens, sessions) will land as `sane` subcommands.
Apps scaffolded before the rename carry `sane_base_version` in their
`[tool.sane]` manifest; `sane doctor` still reads it.

Most of the 16 plugins are Spec-Kit scaffolds — a README, a CLAUDE.md, and
`.specify/` templates — with no source yet; `maps` and `costs` have code. A plugin joins the uv
workspace when it grows a `pyproject.toml`. Each
plugin's README names the sane-core socket it fills, or none.

CI: every workflow sits in `.github/workflows/` at the repo root, the only
place GitHub runs them. `cli.yml` checks the CLI; `core.yml` checks sane-core's
backend, frontend, licences and Docker builds; `core-security.yml` scans every
pull request and push (gitleaks, Semgrep, pip-audit, pnpm audit) and runs
weekly; `release.yml` builds sane-core on a `core/v*` tag and sane-cli on a
`cli/v*` tag, after a security gate (for sane-core it also scans both Docker
images with Trivy), and publishes them to PyPI.
Deploys don't run from this repository; they go through a separate,
reviewed operations repository.
`ci-backend.yml`, `ci-frontend.yml`, `ci-licenses.yml`, `sec-continuous.yml`
and `sec-release.yml` are reusable workflows (`workflow_call`) that sane-core's
workflows and apps built on Sane both call; see
`core/docs/BUILDING_ON_SANE.md`.

Licences: no dependency may be GPL or AGPL (LGPL is allowed).
`python3 scripts/licenses.py check` checks the uv workspace and
`core/frontend`; `python3 scripts/licenses.py notices` rewrites
`THIRD_PARTY_NOTICES`.

Versioning: each component is tagged on its own (`core/vX.Y.Z`,
`cli/vX.Y.Z`). Pin to a package tag, never to this repo. sane-core releases so far are
`core/v1.1.0a1` to `core/v1.1.0a3`; see
[Releases](https://github.com/tortu-ai/sane/releases).
