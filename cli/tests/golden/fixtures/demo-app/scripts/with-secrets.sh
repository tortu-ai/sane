#!/usr/bin/env bash
# Runs a command with demo-app's secrets, from wherever .env's
# SECRETS_PROVIDER points (the values in .env itself, 1Password, or a
# pinned secrets plugin). See ../.env.example.
#
#   scripts/with-secrets.sh docker compose -f deploy/docker-compose.prod.yml up -d
#   scripts/with-secrets.sh --check     # is the provider ready? shows no values
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
if [ "${1:-}" = "--check" ]; then
  exec python3 -I "$root/scripts/secrets/run.py" "$root" --check
fi
exec python3 -I "$root/scripts/secrets/run.py" "$root" -- "$@"
