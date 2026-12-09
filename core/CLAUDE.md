# CLAUDE.md: sane-core

Context for coding agents working in `core/`. Keep it short; the docs hold
the detail.

## What this is

sane-core is the runtime every Sane app installs: sign-in, groups and roles,
plugins, demo mode, encrypted connections, background jobs, translations and
an audit log. Apps pin it as a dependency and never copy its code. It lives
in the `tortu-community/sane` monorepo beside `cli/` (the `sane` command),
`plugins/` and `site/` (sane.build). Start with [`README.md`](./README.md)
and [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md).

## Stack

- **Backend** (`backend/`): Python 3.11 or 3.12, uv, FastAPI, Pydantic 2,
  SQLAlchemy 2 (async) with `asyncpg`, Alembic. ruff (line length 100,
  target py311), pytest.
- **Storage:** PostgreSQL everywhere, tests included. SQLite is refused at
  startup.
- **Frontend** (`frontend/`): Next.js 15 (App Router), React 19, TypeScript
  strict, Tailwind 4, pnpm.
- **Shared UI** (`ui/`): `@tortu-ai/sane-ui`, design tokens and shadcn
  primitives on Base UI, light and dark themes.
- **Deploy** (`deploy/`, `DEPLOY.md`): Docker images and a compose stack
  behind a reverse proxy.

## Commands

```bash
./scripts/dev.sh        # Postgres in Docker, API and screens with hot reload
./scripts/test.sh       # the full suite CI runs
./scripts/security.sh   # pip-audit and pnpm audit

cd backend && uv run pytest                     # backend tests
cd backend && uv run alembic upgrade head       # apply migrations
cd backend && uv run alembic revision --autogenerate -m "what changed"
cd frontend && pnpm tsc --noEmit                # type check
```

Tests need `TEST_DATABASE_URL`; each test gets a fresh database cloned from a
template, never the dev database. [`docs/SETUP.md`](./docs/SETUP.md) has the
full walk-through.

## Where things live

| Path | What |
|---|---|
| `backend/sane_core/` | The package: `auth/`, `tenancy/`, `plugins/`, `connections/`, `jobs/`, `i18n/`, `audit/` and the rest |
| `backend/sane_core/alembic/` | Sane's migrations, shipped in the package |
| `backend/tests/` | pytest suites |
| `frontend/app/` | Next.js routes |
| `frontend/lib/api/` | API client; components never call `fetch()` directly |
| `ui/` | `@tortu-ai/sane-ui` |
| `changes/` | Changelog fragments, one per PR (see `changes/README.md`) |
| `docs/` | Guides, the security baseline and the ASVS checklist |
| `docs/adr/` | Decision records |
| `specs/` | Spec Kit specs from earlier features, kept as history |

## Conventions

- **Commits and PRs:** PRs are squash-merged, so each PR is one commit on
  `main`. Its title starts with the number `YY.RN.CN` (year, release, commit;
  `26.00.CCC` before the first public release).
- **Changelog:** add a fragment under `changes/` named for the PR
  (`<PR>.<type>.md`) instead of editing `CHANGELOG.md`. A release builds the
  changelog with towncrier ([`docs/RELEASING.md`](./docs/RELEASING.md)).
- **Doc file names:** `Title_Case_With_Underscores`.
- **Python:** type hints on signatures, Pydantic models for every request and
  response body, async database access only, logging instead of `print()`,
  no bare `except`.
- **TypeScript:** strict, Zod for runtime validation, no `any`; server
  components unless a client one is needed.
- **Errors:** fail loudly, never swallow an exception, and never send a stack
  trace to a client; the API answers with the shared error envelope.
- **Tenancy:** every app row belongs to a group, and reads go through the
  one scoped query. The tenant-isolation tests guard this.
- **Dependencies:** a new runtime dependency needs a decision record in
  `docs/adr/` and an entry in `THIRD_PARTY_NOTICES` at the repo root.

## Before you commit

- Tests and linters pass (`./scripts/test.sh`).
- No secrets in code, config or test data; `.env` stays out of git.
- Inputs are validated with Pydantic or Zod, and protected routes check the
  signed-in user.
- Auth, credentials, sessions or public API changes get a security review;
  see [`docs/SECURITY.md`](./docs/SECURITY.md).

## Gotchas

- **Alembic is async:** `env.py` runs migrations through an async adapter.
  The stock sync template doesn't work.
- **`frontend/middleware.ts` runs on the Edge runtime:** it can only see
  that the session cookie exists. The backend checks the session on the
  first API call.
- **Connection keys:** after changing `CONNECTIONS_MASTER_KEY`, re-encrypt
  stored connections with `python -m sane_core.cli connections rotate-keys`.
- **Hot reload in Docker** needs the volume mounts in `docker-compose.yml`.
