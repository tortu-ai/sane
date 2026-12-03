#!/usr/bin/env bash
# Run the full Sane test + lint suite locally.
#
# Backend: ruff check, ruff format --check, pytest + coverage (sysmon backend
# for correct async tracking). Coverage gate: 100% on sane_core/auth/*, 80% elsewhere.
# The backend tests need Postgres at TEST_DATABASE_URL (default
# postgres:postgres@localhost:5432/sane_test); see docs/SETUP.md.
#
# Frontend: tsc --noEmit, eslint, production build.

set -euo pipefail

cd "$(dirname "$0")/.."

echo "==================================================================="
echo "  Backend — ruff check"
echo "==================================================================="
(cd backend && uv run ruff check .)

echo
echo "==================================================================="
echo "  Backend — ruff format --check"
echo "==================================================================="
(cd backend && uv run ruff format --check .)

echo
echo "==================================================================="
echo "  Backend — pytest with coverage"
echo "==================================================================="
(cd backend && COVERAGE_CORE=sysmon uv run pytest --cov=sane_core --cov-report=term)

echo
echo "==================================================================="
echo "  Frontend — TypeScript"
echo "==================================================================="
(cd frontend && pnpm tsc --noEmit)

echo
echo "==================================================================="
echo "  Frontend — ESLint"
echo "==================================================================="
(cd frontend && pnpm lint)

echo
echo "==================================================================="
echo "  Frontend — production build"
echo "==================================================================="
(cd frontend && pnpm build)

echo
echo "[test] All checks passed."
