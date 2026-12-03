"""Provider `env`: values come from .env itself, which run.py has already read.

Nothing to fetch. Required keys that are still empty are named on stderr, so a
missing value is obvious, but the command still runs (demo mode needs none).
"""

from __future__ import annotations

import sys


def prepare(keys, settings, command):
    missing = [e.key for e in keys if not e.optional]
    if missing:
        print(f"secrets: empty in .env: {', '.join(missing)}", file=sys.stderr)
    return {}, command
