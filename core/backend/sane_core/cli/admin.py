"""Admin role management — grant/revoke Sane admin.

See ADR-0008 §2. Requires direct DB access; not exposed as an HTTP route.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime

from sqlalchemy import select

from sane_core.auth.models import Session as AuthSession
from sane_core.auth.models import User
from sane_core.auth.service import get_user_by_email
from sane_core.database import get_sessionmaker


def add_admin_subparser(subparsers: argparse._SubParsersAction) -> None:
    admin = subparsers.add_parser("admin", help="Sane admin role management")
    admin_sub = admin.add_subparsers(dest="admin_command", required=True)

    grant = admin_sub.add_parser("grant", help="Promote a user to Sane admin")
    grant.add_argument("email", help="User email")
    grant.add_argument(
        "--force",
        action="store_true",
        help="Proceed even if the target has active sessions",
    )
    grant.set_defaults(func=_run_grant)

    revoke = admin_sub.add_parser("revoke", help="Demote a user from Sane admin")
    revoke.add_argument("email", help="User email")
    revoke.set_defaults(func=_run_revoke)


async def _user_has_active_sessions(db, user: User) -> bool:
    now = datetime.now(UTC)
    stmt = select(AuthSession).where(
        AuthSession.user_id == user.id,
        AuthSession.expires_at > now,
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none() is not None


async def _run_grant(args: argparse.Namespace) -> int:
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as db:
        user = await get_user_by_email(db, args.email)
        if user is None:
            print(f"No user with email {args.email!r}", file=_stderr())
            return 1
        if user.is_sane_admin:
            print(f"{user.email} is already a Sane admin.")
            return 0
        if not args.force and await _user_has_active_sessions(db, user):
            print(
                f"{user.email} has an active session. Pass --force to grant "
                "admin anyway, or wait for sessions to expire.",
                file=_stderr(),
            )
            return 1
        user.is_sane_admin = True
        await db.commit()
        print(f"Granted Sane admin to {user.email}.")
        return 0


async def _run_revoke(args: argparse.Namespace) -> int:
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as db:
        user = await get_user_by_email(db, args.email)
        if user is None:
            print(f"No user with email {args.email!r}", file=_stderr())
            return 1
        if not user.is_sane_admin:
            print(f"{user.email} is not a Sane admin.")
            return 0
        user.is_sane_admin = False
        await db.commit()
        print(f"Revoked Sane admin from {user.email}.")
        return 0


def _stderr():
    return sys.stderr
