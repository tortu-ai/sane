# sane

The web-app substrate for 78 Ventures. One product, three components.

**Website:** [sane.build](https://sane.build) · **Live demo:** [core.sane.build](https://core.sane.build)

| folder     | package   | what it is                                                     |
|------------|-----------|----------------------------------------------------------------|
| `core/`    | sane-core | the runtime every Sane app installs; `core/backend/sane_core` (Python) + `core/frontend` (Next.js) |
| `cli/`     | sane-cli  | the `sane` command: `sane init`, `sane boot`, `sane doctor`, `sane upgrade`, `sane set-hostname`, `sane new-plugin` |
| `plugins/` | sane-plugin-&lt;id&gt; | optional plugins, one folder each (`plugins/<id>/`)          |
| `docs/`    | —         | docs for Sane as a whole                                       |

Where the code came from is in [`docs/HISTORY.md`](docs/HISTORY.md). Design
history (decision records, plans) lives in a separate private repository.

## Words

- **Sane** is the platform as a whole.
- **sane-core** is the runtime library. "core" means sane-core and nothing else.
- **sane-cli** is the package that installs the `sane` command.
- An app's own business logic lives in its **domain** folder
  (`backend/app/domain/`), never in a folder called `core`.

An app never contains a copy of Sane. It lists sane-core as a pinned
dependency, the way it lists FastAPI.

## Install the command

```bash
uv tool install "git+https://github.com/tortu-ai/sane#subdirectory=cli"
sane --version
```

## State of play

`core/` is not a Python package at its root; the package is `core/backend`
and there is a JS frontend beside it.

`cli/` was `base/` (the `sane-base` package) until December 2026. The separate
`boot/` package (`sane-boot`) was folded into it as `sane boot`, and the
docs-only operator-CLI stub that used to sit in `cli/` was dropped; operator
commands (admin roles, tokens, sessions) will land as `sane` subcommands.
Apps scaffolded before the rename carry `sane_base_version` in their
`[tool.sane]` manifest; `sane doctor` still reads it.

The 14 plugins are Spec-Kit scaffolds — a README, a CLAUDE.md, and
`.specify/` templates — with no source yet. They are not
workspace members yet; add each one as it grows a `pyproject.toml`. Each
plugin's README names the sane-core socket it fills, or none.

CI: every workflow sits in `.github/workflows/` at the repo root, the only
place GitHub runs them. `cli.yml` checks the CLI; `core.yml` checks sane-core's
backend, frontend, licences and Docker builds; `core-security.yml` scans every
pull request and push (gitleaks, Semgrep, pip-audit, pnpm audit) and runs
weekly; `core-release.yml` builds sane-core on a `core/v*` tag, after a security gate
that also scans both Docker images with Trivy.
`core-deploy.yml` runs only by hand, since its droplet steps predate the
monorepo.
`ci-backend.yml`, `ci-frontend.yml`, `ci-licenses.yml`, `sec-continuous.yml`
and `sec-release.yml` are reusable workflows (`workflow_call`) that sane-core's
workflows and apps built on Sane both call; see
`core/docs/BUILDING_ON_SANE.md`.

Licences: no dependency may be GPL or AGPL (LGPL is allowed).
`python3 scripts/licenses.py check` checks the uv workspace and
`core/frontend`; `python3 scripts/licenses.py notices` rewrites
`THIRD_PARTY_NOTICES`.

Versioning: each component is tagged on its own (`core/vX.Y.Z`,
`cli/vX.Y.Z`). Pin to a package tag, never to this repo. No tags exist yet.
