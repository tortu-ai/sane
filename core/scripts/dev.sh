#!/usr/bin/env bash
# Start the Sane dev environment via Docker Compose.
#
# Secrets come through scripts/with-secrets.sh: from .env itself, or from
# 1Password, whichever .env's SECRETS_PROVIDER picks (see .env.example).

set -euo pipefail

cd "$(dirname "$0")/.."

if [[ ! -f .env ]]; then
    echo "[dev] No .env yet. Copy the template, then either fill in SECRET_KEY," >&2
    echo "      CONNECTIONS_MASTER_KEY" >&2
    echo "      (and the other empty values) or set SECRETS_PROVIDER=1password:" >&2
    echo "    cp .env.example .env" >&2
    echo "    python3 -c \"import secrets; print(secrets.token_hex(32))\"   # a SECRET_KEY" >&2
    echo "    python3 -c \"import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())\"   # a CONNECTIONS_MASTER_KEY" >&2
    exit 1
fi

echo "[dev] Starting Sane (backend + frontend)..."
scripts/with-secrets.sh docker compose up "$@"
