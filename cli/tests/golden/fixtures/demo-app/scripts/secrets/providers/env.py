"""Provider `env`: values come from .env itself, which run.py has already read.

Nothing to fetch. Required keys that are still empty are named on stderr, so a
missing value is obvious, but the command still runs (demo mode needs none).
"""

from __future__ import annotations

import sys

name = "env"
api = 1
# The values sit in .env as plain text.
writes_to_disk = True


def references(keys, settings):
    """Every key lives in .env."""
    return {e.key: ".env" for e in keys}


def check(keys, settings):
    """Keys that are required and still empty in .env (names only)."""
    missing = [e.key for e in keys if not e.optional]
    return [f"empty in .env: {', '.join(missing)}"] if missing else []


def launch(keys, settings, command):
    missing = [e.key for e in keys if not e.optional]
    if missing:
        print(f"secrets: empty in .env: {', '.join(missing)}", file=sys.stderr)
    return {}, command


# The name before interface version 1; kept for apps that call it.
prepare = launch
