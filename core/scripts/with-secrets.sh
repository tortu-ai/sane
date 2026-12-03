#!/usr/bin/env bash
# Runs a command with sane-core's secrets, from wherever .env's
# SECRETS_PROVIDER points (the values in .env itself, or 1Password).
# See ../.env.example. The same runner sane-cli puts in every app.
#
#   scripts/with-secrets.sh docker compose up
#   scripts/with-secrets.sh docker compose -f docker-compose.prod.yml up -d --build
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 -I "$root/scripts/secrets/run.py" "$root" -- "$@"
