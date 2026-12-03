# SPDX-License-Identifier: Apache-2.0
"""``send_email``: render a template and send it through an email connection."""

from __future__ import annotations

import json
import logging
import smtplib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx
from pydantic import TypeAdapter
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.models import User
from sane_core.config import get_settings
from sane_core.connections import crypto
from sane_core.connections.models import Connection, ConnectionType, HealthStatus, OwnerKind
from sane_core.connections.schemas import (
    EmailAddress,
    ResendCredential,
    SmtpCredential,
)
from sane_core.connections.service import ConnectionOwner
from sane_core.email import backends
from sane_core.email.errors import (
    EmailConnectionAmbiguousError,
    EmailConnectionMissingError,
    EmailSendError,
)
from sane_core.email.templates import render_template
from sane_core.errors import ValidationError

logger = logging.getLogger(__name__)

EMAIL_CONNECTION_TYPES = (ConnectionType.SMTP, ConnectionType.RESEND)

_address: TypeAdapter[str] = TypeAdapter(EmailAddress)
_credentials: TypeAdapter[SmtpCredential | ResendCredential] = TypeAdapter(
    SmtpCredential | ResendCredential
)


@dataclass(frozen=True)
class SentEmail:
    """What :func:`send_email` did."""

    backend: str  # "smtp", "resend" or "console"
    connection_id: str | None  # None for the console backend
    template: str
    language: str


def _recipient(to: str | User) -> tuple[str, str | None]:
    """The address to send to and the language the recipient prefers."""
    if isinstance(to, User):
        return to.email, to.preferred_language
    try:
        return _address.validate_python(to), None
    except PydanticValidationError:
        msg = "The recipient is not a valid email address."
        raise ValidationError(msg) from None


def _owner(group_id: str | None, app_id: str | None) -> ConnectionOwner:
    if group_id is not None:
        return ConnectionOwner.group(group_id)
    resolved = app_id or get_settings().app_id
    if not resolved:
        msg = "No app id to find the app's email connection by."
        raise EmailConnectionMissingError(msg, hint="Set APP_ID, or pass app_id or group_id.")
    return ConnectionOwner.app(resolved)


async def find_email_connection(
    db: AsyncSession, *, owner: ConnectionOwner, name: str | None = None
) -> Connection:
    """The owner's smtp or resend connection (the one called *name*, if given).

    Raises :class:`EmailConnectionMissingError` when there is none and
    :class:`EmailConnectionAmbiguousError` when there are several and no
    *name* picks one.
    """
    stmt = select(Connection).where(
        Connection.owner_kind == owner.kind.value,
        Connection.owner_id == owner.id,
        Connection.provider_type.in_(EMAIL_CONNECTION_TYPES),
    )
    if name is not None:
        stmt = stmt.where(Connection.name == name)
    found = list((await db.execute(stmt.order_by(Connection.created_at))).scalars())
    if not found:
        what = "app" if owner.kind is OwnerKind.APP else owner.kind.value
        called = f" called {name!r}" if name is not None else ""
        msg = f"No email connection{called} for this {what} ({owner})."
        raise EmailConnectionMissingError(msg, hint="Add an smtp or resend connection.")
    if len(found) > 1:
        msg = f"{owner} has {len(found)} email connections; name the one to use."
        raise EmailConnectionAmbiguousError(msg, hint="Pass connection_name.")
    return found[0]


async def _record(db: AsyncSession, connection: Connection, health: HealthStatus) -> None:
    connection.health_status = health
    connection.last_used_at = datetime.now(UTC)
    await db.flush()


async def send_email(
    db: AsyncSession,
    *,
    to: str | User,
    template: str,
    context: Mapping[str, object] | None = None,
    group_id: str | None = None,
    app_id: str | None = None,
    connection_name: str | None = None,
    language: str | None = None,
    template_dirs: Sequence[Path] = (),
) -> SentEmail:
    """Render *template* for *to* and send it.

    *to* is an address or a :class:`User`; for a user the template's
    language follows ``preferred_language`` (``language`` overrides it), and
    falls back to English. The email goes out through the app's email
    connection (``APP_ID``, or *app_id*), or the group's when *group_id* is
    given; *connection_name* picks one when the owner has several. On a
    send the connection's ``last_used_at`` and ``health_status`` are updated
    (``ok`` or ``failed``) and flushed; the caller commits.

    With ``EMAIL_BACKEND=console`` no connection is needed and nothing is
    sent: the message is logged and kept in
    :func:`sane_core.email.console_outbox`.

    Raises :class:`EmailTemplateError`, :class:`EmailConnectionMissingError`,
    :class:`EmailConnectionAmbiguousError`, :class:`EmailSendError`, or
    :class:`sane_core.errors.ValidationError` for a bad address. None of
    their messages contains the connection's secret.
    """
    address, preferred = _recipient(to)
    rendered = render_template(
        template, context, language=language or preferred, template_dirs=template_dirs
    )

    if get_settings().email_backend == "console":
        backends.send_console(address, rendered)
        return SentEmail("console", None, rendered.template, rendered.language)

    owner = _owner(group_id, app_id)
    connection = await find_email_connection(db, owner=owner, name=connection_name)
    kind = connection.provider_type.value
    try:
        credentials = _credentials.validate_python(
            json.loads(crypto.decrypt(connection.encrypted_credentials, connection.key_version))
        )
        if isinstance(credentials, SmtpCredential):
            await backends.send_smtp(credentials, address, rendered)
        else:
            await backends.send_resend(credentials, address, rendered)
    except (
        crypto.CredentialTamperError,
        PydanticValidationError,
        ValueError,
        smtplib.SMTPException,
        OSError,
        httpx.HTTPError,
    ) as exc:
        reason = type(exc).__name__
        logger.warning(
            "email.send_failed connection=%s type=%s reason=%s", connection.id, kind, reason
        )
        await _record(db, connection, HealthStatus.FAILED)
        msg = f"Sending email through connection {connection.id} ({kind}) failed: {reason}."
        raise EmailSendError(msg) from None

    await _record(db, connection, HealthStatus.OK)
    logger.info(
        "email.sent connection=%s type=%s template=%s language=%s",
        connection.id,
        kind,
        rendered.template,
        rendered.language,
    )
    return SentEmail(kind, connection.id, rendered.template, rendered.language)
