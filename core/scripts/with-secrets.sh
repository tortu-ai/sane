#!/usr/bin/env bash
# Runs a command with sane-core's secrets, from wherever .env's
# SECRETS_PROVIDER points (the values in .env itself, 1Password, or a pinned
# secrets plugin; ../docs/SECRETS_PROVIDERS.md).
# See ../.env.example. The same runner sane-cli puts in every app.
#
#   scripts/with-secrets.sh docker compose up
#   scripts/with-secrets.sh docker compose -f docker-compose.prod.yml up -d --build
#   scripts/with-secrets.sh --check     # is the provider ready? shows no values
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
if [ "${1:-}" = "--check" ]; then
  exec python3 -I "$root/scripts/secrets/run.py" "$root" --check
fi
exec python3 -I "$root/scripts/secrets/run.py" "$root" -- "$@"
