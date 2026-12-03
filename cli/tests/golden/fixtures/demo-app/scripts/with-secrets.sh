#!/usr/bin/env bash
# Runs a command with demo-app's secrets, from wherever .env's
# SECRETS_PROVIDER points (the values in .env itself, or 1Password).
# See ../.env.example.
#
#   scripts/with-secrets.sh docker compose -f deploy/docker-compose.prod.yml up -d
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 -I "$root/scripts/secrets/run.py" "$root" -- "$@"
