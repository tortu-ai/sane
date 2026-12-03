#!/usr/bin/env bash
# Starts sane-core's API for the accessibility suite (see playwright.config.ts).
#
# A fresh Postgres database every run (DATABASE_URL from env.ts, dropped and
# made again here), migrated to head, then uvicorn. ENV=test
# with throwaway values: nothing here is a production setting, and nothing
# here adds a way in that production has. Users sign up through the normal
# password sign-up (SIGNUP_MODE defaults to open).
set -euo pipefail

cd "$(dirname "$0")/../../backend"

: "${DATABASE_URL:?}"
uv run python - <<'PY'
import asyncio
import os

import asyncpg
from sqlalchemy.engine import make_url

url = make_url(os.environ["DATABASE_URL"])
admin = url.set(drivername="postgresql", database="postgres")


async def main() -> None:
    conn = await asyncpg.connect(admin.render_as_string(hide_password=False))
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)')
        await conn.execute(f'CREATE DATABASE "{url.database}"')
    finally:
        await conn.close()


asyncio.run(main())
PY
uv run alembic upgrade head
exec uv run uvicorn sane_core.main:app --host 127.0.0.1 --port "${A11Y_API_PORT:?}"
