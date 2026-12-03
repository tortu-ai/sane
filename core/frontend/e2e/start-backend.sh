#!/usr/bin/env bash
# Starts sane-core's API for the accessibility suite (see playwright.config.ts).
#
# A fresh SQLite database every run, migrated to head, then uvicorn. ENV=test
# with throwaway values: nothing here is a production setting, and nothing
# here adds a way in that production has. Users sign up through the normal
# password sign-up (SIGNUP_MODE defaults to open).
set -euo pipefail

cd "$(dirname "$0")/../../backend"

rm -f "${A11Y_DB_FILE:?}"
uv run alembic upgrade head
exec uv run uvicorn sane_core.main:app --host 127.0.0.1 --port "${A11Y_API_PORT:?}"
