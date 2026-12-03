# SPDX-License-Identifier: Apache-2.0
"""Writing audit events: :func:`record_audit`.

Call it from a service function after the change it records, in the same
transaction, so the event is kept exactly when the change is. It flushes but
never commits.

``details`` must be small and must not hold secrets. As a backstop,
:func:`record_audit` drops any key whose name looks like a secret
(``password``, ``token``, ``secret``, ``credential``, ``*_key`` ...) and lists
the dropped names under ``"redacted"``, and refuses details larger than
:data:`MAX_DETAILS_CHARS` once serialized.
"""

from __future__ import annotations

import json
import re
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any

from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.audit.models import AuditEvent
from sane_core.auth.models import User

if TYPE_CHECKING:
    from sane_core.service_keys.service import ServicePrincipal

MAX_DETAILS_CHARS = 2000

#: The current request's id. Whatever assigns request ids (a middleware, a
#: proxy header reader) sets it; :func:`record_audit` reads it when no
#: ``request_id`` is passed.
request_id_var: ContextVar[str | None] = ContextVar("sane_request_id", default=None)

_SECRET_NAME = re.compile(
    r"pass(word)?|secret|token|credential|authorization|cookie|private|(^|_)key$|api_?key",
    re.IGNORECASE,
)


class AuditDetailsTooLargeError(ValueError):
    """``details`` is bigger than an audit row should carry."""


def _scrub(value: Any, dropped: list[str]) -> Any:
    if isinstance(value, dict):
        kept = {}
        for name, item in value.items():
            if _SECRET_NAME.search(str(name)):
                dropped.append(str(name))
                continue
            kept[str(name)] = _scrub(item, dropped)
        return kept
    if isinstance(value, list | tuple | set | frozenset):
        items = sorted(value, key=str) if isinstance(value, set | frozenset) else value
        return [_scrub(item, dropped) for item in items]
    if value is None or isinstance(value, bool | int | float | str):
        return value
    return str(value)


def clean_details(details: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return *details* without secret-looking keys; raise if it's too big."""
    if not details:
        return None
    dropped: list[str] = []
    cleaned = _scrub(details, dropped)
    if dropped:
        cleaned["redacted"] = sorted(set(dropped))
    if len(json.dumps(cleaned, sort_keys=True)) > MAX_DETAILS_CHARS:
        msg = f"Audit details are limited to {MAX_DETAILS_CHARS} characters."
        raise AuditDetailsTooLargeError(msg)
    return cleaned


async def record_audit(
    db: AsyncSession,
    *,
    action: str,
    actor: User | ServicePrincipal | None = None,
    acting_as: tuple[str, str] | None = None,
    tenant_id: str | None = None,
    target_kind: str | None = None,
    target_id: str | None = None,
    details: dict[str, Any] | None = None,
    request_id: str | None = None,
) -> AuditEvent:
    """Append one audit event and return it.

    * ``actor``: a :class:`User`, a service key's ``ServicePrincipal``, or
      ``None`` for Sane itself (``"system"``).
    * ``acting_as``: ``(kind, id)`` of whom the actor acted as. For a service
      key it defaults to the key's owner (``("app", "helm")``).
    * ``tenant_id``: the group it happened in; for a service key it defaults
      to the principal's group.
    * ``request_id``: defaults to :data:`request_id_var`.
    """
    if isinstance(actor, User):
        actor_kind, actor_id = "user", actor.id
    elif actor is None:
        actor_kind, actor_id = "system", None
    else:  # a service key's principal
        actor_kind, actor_id = "service_key", actor.key_id
        if acting_as is None:
            acting_as = (str(actor.owner_kind), actor.owner_id)
        if tenant_id is None:
            tenant_id = actor.tenant_id
    event = AuditEvent(
        actor_kind=actor_kind,
        actor_id=actor_id,
        acting_as_kind=acting_as[0] if acting_as else None,
        acting_as_id=acting_as[1] if acting_as else None,
        tenant_id=tenant_id,
        action=action,
        target_kind=target_kind,
        target_id=target_id,
        request_id=request_id or request_id_var.get(),
        details=clean_details(details),
    )
    db.add(event)
    await db.flush()
    return event
