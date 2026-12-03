#!/usr/bin/env bash
# Security sweep for demo-app: dependency audits for both halves.

set -euo pipefail
cd "$(dirname "$0")/.."

echo "[security] backend: pip-audit via uv"
(cd backend && uv run --with pip-audit pip-audit || true)

echo "[security] frontend: pnpm audit"
(cd frontend && pnpm audit || true)

echo "[security] substrate: check for flagged sane-core releases"
sane upgrade --check || true
