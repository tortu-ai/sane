#!/usr/bin/env bash
# Run the demo-app test suites (backend + frontend build check).

set -euo pipefail
cd "$(dirname "$0")/.."

echo "[test] backend: pytest"
(cd backend && uv run pytest)

echo "[test] frontend: next build (type + lint gate)"
(cd frontend && pnpm build)

echo "[test] all suites passed."
