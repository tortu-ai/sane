#!/usr/bin/env bash
# Start the demo-app dev environment at demo.localhost
# (Constitution §III.4 dev-server pattern; scaffolded by sane-cli 2.0.0).

set -euo pipefail
cd "$(dirname "$0")/.."

DEV_HOST="demo.localhost"
DEV_URL="http://$DEV_HOST:3000"
if [ -f ".dev-certs/$DEV_HOST.pem" ]; then
    DEV_URL="https://$DEV_HOST:3000"
fi

echo "[dev] Starting demo-app backend (uvicorn) + frontend (next dev)..."
(cd backend && ../scripts/with-secrets.sh uv run uvicorn app.main:app --reload --port 8000) &
BACKEND_PID=$!
trap 'kill "$BACKEND_PID" 2>/dev/null || true' EXIT

echo "[dev] demo-app → $DEV_URL"
# Browser-open to the dev URL (best-effort, macOS `open` / Linux `xdg-open`).
if command -v open >/dev/null 2>&1; then
    (sleep 3 && open "$DEV_URL") &
elif command -v xdg-open >/dev/null 2>&1; then
    (sleep 3 && xdg-open "$DEV_URL") &
fi

# NODE_ENV is forced: shells exporting NODE_ENV=production break `next dev`.
cd frontend && NODE_ENV=development pnpm dev --port 3000
