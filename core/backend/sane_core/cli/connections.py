"""Connection key rotation: ``python -m sane_core.cli connections rotate-keys``.

After adding a new key version to CONNECTIONS_KEYS, this re-encrypts every
stored secret under the newest key. See :mod:`sane_core.connections.crypto`.
"""

from __future__ import annotations

import argparse
import sys

from sane_core.connections.service import rotate_connection_keys
from sane_core.database import get_sessionmaker


def add_connections_subparser(subparsers: argparse._SubParsersAction) -> None:
    connections = subparsers.add_parser("connections", help="Stored connection secrets")
    sub = connections.add_subparsers(dest="connections_command", required=True)
    rotate = sub.add_parser(
        "rotate-keys", help="Re-encrypt every connection secret with the newest key"
    )
    rotate.set_defaults(func=_run_rotate)


async def _run_rotate(_args: argparse.Namespace) -> int:
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as db:
        result = await rotate_connection_keys(db)
        await db.commit()
    print(f"Re-encrypted {result.rotated} connection(s) with key version {result.current_version}.")
    if result.failed:
        print(
            f"{len(result.failed)} connection(s) could not be decrypted and were left as they "
            f"were: {', '.join(result.failed)}. Is a key version missing from CONNECTIONS_KEYS?",
            file=sys.stderr,
        )
        return 1
    return 0
