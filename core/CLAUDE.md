# CLAUDE.md — Sane Project Context

> This file loads automatically at the start of every Claude Code session in this repo. Keep it high-signal and scannable. Do not duplicate content from the sane-dev reference library — point to it.

---

## Project

**Sane** is a unified operations workspace — a personal app OS. It is the platform every Tortu/78V application is built on.

- **Repo:** https://github.com/Tortu-AI/sane-core
- **Status:** Phase 1 (Foundation) in progress
- **Architecture:** sane-dev reference library, `sane-dev/design/`
- **ADRs:** `sane-dev/adr/`
- **Reference library (ADRs, design, plans):** **sane-dev** — separate repo, typically cloned as a sibling of `sane-core`

---

## Stack Quick Reference

### Backend
- **Language:** Python 3.11
- **Package manager:** uv (Astral) — see `pyproject.toml`, `uv.lock`
- **Framework:** FastAPI + Pydantic v2
- **ORM:** SQLAlchemy 2.0 (async) with Alembic migrations
- **Driver:** `asyncpg` — Postgres only, in dev, tests and prod (SQLite is refused at startup)
- **Auth:** `passlib[bcrypt]` rounds=12, session tokens via `secrets.token_hex(32)`
- **Crypto:** `cryptography` (Fernet) for connection credentials
- **Lint/format:** ruff (line-length=100, target-version=py311)
- **Tests:** pytest + pytest-asyncio + pytest-cov + httpx

### Frontend
- **Framework:** Next.js 15 (App Router only, no Pages Router)
- **Runtime:** React 19
- **Language:** TypeScript strict mode
- **Styling:** Tailwind 4 with `@theme` block consuming LCH tokens
- **Primitives:** shadcn/ui (owned source in `ui/src/components/ui/`, the `@tortu-ai/sane-ui` package, on Base UI)
- **State:** Zustand (client) + TanStack Query (server)
- **Forms:** React Hook Form + Zod
- **Theming:** next-themes
- **Package manager:** pnpm

### Infrastructure
- **Dev:** Docker Compose (Postgres container + hot-reload)
- **Prod:** Docker Compose (PostgreSQL + nginx + uvicorn workers)
- **CI:** GitHub Actions (ruff, pytest, tsc, pnpm build, pip-audit, pnpm audit)

---

## Dev Commands

```bash
# Start dev environment (Docker)
./scripts/dev.sh

# Run full test suite
./scripts/test.sh

# Run security audits
./scripts/security.sh

# Backend only
cd backend && uv run uvicorn sane_core.main:app --reload

# Frontend only
cd frontend && pnpm dev

# Backend tests with coverage
cd backend && uv run pytest --cov=sane_core --cov-report=term-missing

# Apply migrations
cd backend && uv run alembic upgrade head

# Create new migration
cd backend && uv run alembic revision --autogenerate -m "description"

# Frontend type check
cd frontend && pnpm tsc --noEmit

# shadcn component install
cd frontend && pnpm dlx shadcn@latest add <component>
```

---

## Conventions

### File Naming
Title_Case_With_Underscores (per house rules). Not dashes, not spaces.

### Commit Messages
`YY.SS.VV type(scope): description` with captain's-log body (What delivered / Why this approach / Downstream impacts).

### Branch Naming
`type/short_description` — e.g., `feat/auth_session_refresh`, `fix/registry_health_poll`.

### Python Style
- Type hints on function signatures
- Docstrings on all public functions
- f-strings for formatting
- No bare `except` — explicit exception types
- No `print()` — use logging
- Pydantic v2 models for all API request/response bodies
- Async all the way down — no sync DB calls

### TypeScript Style
- `"strict": true` throughout
- Zod schemas for all runtime validation
- No `any` — use `unknown` + narrowing
- All API calls through `lib/api/client.ts` — never raw `fetch()` in components
- React Server Components by default; add `"use client"` only when needed

### Error Handling
- Fail loudly. No silent failures, no swallowed exceptions.
- Errors should say what went wrong, where, and what to do.
- Never expose stack traces to API clients — return `{"detail": "..."}` via `HTTPException`.

### Testing
- Unit + integration tests required before every commit
- Auth module: 100% coverage (Phase 1 gate)
- Other modules: 80%+ coverage
- E2E tests (Playwright) for critical user flows before feature complete
- Tests run on Postgres (`TEST_DATABASE_URL`), a fresh database cloned from a template per test — never touch dev DB

### Immutability
- Prefer immutable data structures; never mutate function inputs
- Return new copies instead of modifying in place

### Organization
- Many small files > few large files (200-400 lines typical, 800 max)
- Organize by feature/domain, not by type

---

## Agent Roster

See `AGENTS.md` for the full Tortu agent roster (COS, BLD, PMX, QAE, UID, OPS, RSH, SEC, HPO) and handoff protocol. All GitHub Issues use the structured handoff comment format.

**HITL gates** required for: auth changes, schema migrations, public API endpoint additions, security paths, changes >500 lines or >10 files. QAE opens the gate; HPO approves.

---

## Where Things Live

| Path | What |
|---|---|
| `backend/sane_core/` | FastAPI application (auth, registry, connections, workspace, content, plugins, themes) |
| `backend/sane_core/alembic/` | Sane's migrations (shipped in the package; `alembic.ini` points here) |
| `backend/tests/` | pytest suites |
| `frontend/app/` | Next.js App Router routes |
| `ui/` | `@tortu-ai/sane-ui`: theme tokens, shadcn primitives, shell frame, opt-in PWA shell (pnpm workspace package) |
| `frontend/components/layout/` | Shell, Sidebar, TopBar, etc. |
| `frontend/lib/api/` | API client + per-module fetchers |
| `frontend/lib/stores/` | Zustand stores |
| `deploy/docker/` | Dockerfiles + nginx config |
| `scripts/` | dev.sh, test.sh, security.sh |
| `docs/` | Human-facing docs (setup, security, plugin dev, app contract) |
| `_ephemera/handoffs/cc_prompts/` | Agent handoff artifacts (per-phase response files) |

Architecture docs, ADRs, design artifacts, and engineering plans live in the separate **sane-dev** repo. See `sane-dev/adr/`, `sane-dev/design/`, and `sane-dev/plans/`.

---

## Non-Obvious Gotchas

- **Alembic with async SQLAlchemy:** `env.py` must use `context.configure(url=...)` inside an async adapter — the sync migration template does not work out of the box.
- **Next.js `middleware.ts`:** Auth guard runs in the Edge runtime — can only read cookies, cannot call the DB. Validate session existence by cookie presence; full session verification happens in the Python backend on the first authenticated API call.
- **shadcn token integration:** shadcn's default components reference `hsl(var(--primary))`. Our LCH token system uses CSS custom properties directly (`lch(var(--primary))`). Update the generated component source or wire a bridge layer — do not fight shadcn defaults globally.
- **Fernet master key rotation:** Rotating `CONNECTIONS_MASTER_KEY` requires re-encrypting every stored Connection. No automated migration exists yet — plan for Phase 2.
- **Docker hot reload:** Backend uses `uvicorn --reload`; frontend uses Next.js dev server with Turbopack. Both need volume mounts in `docker-compose.yml` or file changes won't propagate.

---

## References

- Full architecture: sane-dev reference library (`sane-dev/design/`)
- ADRs: `sane-dev/adr/`
- Engineering plans: `sane-dev/plans/`

---

*Last updated: 2026-04-18 — Phase 1 Commit 1*

<!-- SPECKIT START -->
For additional context about technologies to be used, project structure,
shell commands, and other important information, read the current plan:
`specs/001-auth-providers/plan.md` (feature: multi-provider login — Google OAuth,
Microsoft consumers-only OAuth, Resend magic link; constitution at
`.specify/memory/constitution.md`)
<!-- SPECKIT END -->
