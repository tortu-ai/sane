#!/usr/bin/env bash
# Sane backend entrypoint.
#
# Applies pending Alembic migrations, then execs the command provided by
# CMD (typically uvicorn). This replaces the shell process with the real
# server so PID 1 traps signals correctly.

set -euo pipefail

echo "[entrypoint] Applying Alembic migrations..."
alembic upgrade head
echo "[entrypoint] Migrations up to date."

echo "[entrypoint] Starting: $*"
exec "$@"
