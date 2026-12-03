#!/usr/bin/env bash
# Run the dependency-audit suite.
#
# Backend:  pip-audit against uv.lock
# Frontend: pnpm audit against pnpm-lock.yaml
#
# Both fail on HIGH or CRITICAL findings. Informational / low findings are
# reported but do not fail the script — we triage those in SEC review.

set -euo pipefail

cd "$(dirname "$0")/.."

echo "==================================================================="
echo "  Backend — pip-audit"
echo "==================================================================="
(cd backend && uv run pip-audit --desc)

echo
echo "==================================================================="
echo "  Frontend — pnpm audit"
echo "==================================================================="
(cd frontend && pnpm audit --audit-level high)

echo
echo "[security] No high or critical findings."
