# SPDX-License-Identifier: Apache-2.0
"""The persona firewall — the *enforcement* layer's request boundary (D4).

Generalized from CareerForge's ``PersonaResolverMiddleware`` (``cf/cf/resolver.py``).
For scoped routes it resolves the caller's active persona, verifies the persona
belongs to the caller's tenant, and injects the resolved scope onto
``request.state`` using the **same attribute names as CF** — ``user_id`` /
``tenant_id`` / ``persona_id`` — so CF's 183+ header-driven tests and
``test_isolation.py`` pass unchanged once CF re-points at this middleware.

Its refusals are 403s (never absence — absence is the *read* filter's job,
see ``filter.py``):
  * ``persona_required``  — no active persona could be resolved.
  * ``persona_forbidden`` — the active persona belongs to a DIFFERENT tenant
    than the caller (a foreign-tenant borrow attempt).
  * ``group_required``    — a signed-in caller with no group to work in.
  * ``group_forbidden``   — the request names (``X-Sane-Group``) a group other
    than the one the principal source resolved. Refused everywhere, exempt
    paths included, like a foreign-persona borrow.

Generalizations over CF (all wired from settings by ``create_sane_app``):
  * **Active-persona header** is configurable (default ``X-Active-Persona``);
    CF sets it to ``X-CF-Active-Persona``.
  * **Scoped prefixes** decide which paths are gated. If ``None`` the middleware
    is fail-closed (every non-exempt, non-OPTIONS path is gated); pass a
    positive list (e.g. ``("/api/v1/cf",)``) for CF's pass-through-elsewhere
    model.
  * **Exempt prefixes** skip the *persona-required* gate (so a caller with no
    persona yet can still reach persona-management / auth routes) — but a
    foreign-tenant borrow is still refused on exempt paths, matching CF.
  * **Principal source** is pluggable: the default reads sane-core's
    ``sane_session`` cookie (:func:`session_principal_source`); a header-shim
    adapter (:func:`header_shim_principal_source`) mirrors CF's Phase-1
    ``X-CF-Tenant`` / ``X-CF-User`` / ``X-CF-Email`` headers so CF's existing
    tests keep working during migration.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from sane_core.auth.deps import SESSION_COOKIE_NAME
from sane_core.auth.service import get_session_by_token, get_user_by_email
from sane_core.auth.two_step import two_step_satisfied
from sane_core.database import get_sessionmaker
from sane_core.tenancy.errors import error_response
from sane_core.tenancy.models import (
    AdminActingPersona,
    Membership,
    MembershipStatus,
    Persona,
    UserActivePersona,
)

DEFAULT_ACTIVE_PERSONA_HEADER = "X-Active-Persona"

#: Names a group on a service-key request (``sane_core.service_keys``). The
#: firewall never takes a group from it: a request that names a group other
#: than the one the firewall resolved is refused (``group_forbidden``).
GROUP_HEADER = "X-Sane-Group"


@dataclass(frozen=True)
class Principal:
    """The authenticated caller, as the firewall can currently know them.

    ``tenant_id`` is app-tenancy (a group id), NOT the Microsoft ``tid``
    claim (see ``tenancy/models.py``). It is ``None`` for a signed-in user who
    hasn't picked a group yet (or belongs to none). Defaults keep header-shim
    call sites — ``Principal(user_id=..., tenant_id=...)`` — terse.
    """

    user_id: str
    tenant_id: str | None
    email: str | None = None
    is_sane_admin: bool = False


# A principal source resolves the caller from the request. It is given the
# firewall's own DB session so a session-cookie source can look the user up
# without opening a second connection.
PrincipalSource = Callable[[Request, AsyncSession], Awaitable[Principal | None]]


def header_shim_principal_source(
    *,
    tenant_header: str = "X-Tenant-Id",
    user_header: str = "X-User-Id",
    email_header: str = "X-User-Email",
    default_tenant: str | None = None,
    default_user: str | None = None,
    default_email: str | None = None,
) -> PrincipalSource:
    """Build a header-driven principal source (CF Phase-1 shim, generalized).

    .. warning::
       This source trusts whatever the client sends: any caller can claim any
       tenant and user. Use it only in tests, or behind a gateway that strips
       these headers from client requests and sets them itself. Never mount it
       on a public app. The default (:func:`session_principal_source`) derives
       identity from the server-side session instead.

    Reads the caller's tenant/user/email from configurable request headers,
    falling back to the supplied defaults. Never touches the DB. CF migrates by
    configuring ``tenant_header="X-CF-Tenant"`` etc. with its tenant-zero
    defaults, reproducing ``cf.cf.identity.resolve_principal``'s header branch.
    """

    async def _source(request: Request, _session: AsyncSession) -> Principal | None:
        tenant_id = request.headers.get(tenant_header, default_tenant)
        user_id = request.headers.get(user_header, default_user)
        if tenant_id is None or user_id is None:
            return None
        return Principal(
            user_id=user_id,
            tenant_id=tenant_id,
            email=request.headers.get(email_header, default_email),
        )

    return _source


def session_principal_source(
    *,
    default_tenant: str | None = None,
) -> PrincipalSource:
    """Build the default principal source — reads the ``sane_session`` cookie.

    Resolves the substrate ``User`` behind the session cookie (via the same
    service functions ``auth.deps.get_current_user`` uses) without raising: no
    cookie / invalid session / missing user all yield ``None`` (the firewall
    then treats the caller as having no resolvable persona on scoped routes).

    The group is always derived on the server, never from a request header:

    * ``default_tenant`` when set (one shared group id for every user);
    * else the session's active group, if the user is still an approved member;
    * else the user's only group, if they belong to exactly one;
    * else ``None``: the firewall answers ``group_required`` on scoped routes.

    Membership is read on every request, so removing someone takes effect at
    once, even on sessions that already had the group active.
    """

    async def _source(request: Request, session: AsyncSession) -> Principal | None:
        raw_token = request.cookies.get(SESSION_COOKIE_NAME)
        if not raw_token:
            return None
        db_session = await get_session_by_token(session, raw_token)
        if db_session is None:
            return None
        user = await get_user_by_email(session, db_session.user.email)
        if user is None:
            return None
        tenant_id = default_tenant or await _session_group(
            session, user_id=user.id, active_tenant_id=db_session.active_tenant_id
        )
        return Principal(
            user_id=user.id,
            tenant_id=tenant_id,
            email=user.email,
            is_sane_admin=user.is_sane_admin,
        )

    return _source


async def _session_group(
    session: AsyncSession, *, user_id: str, active_tenant_id: str | None
) -> str | None:
    """The group a session works in: its active group, else the user's only one."""
    result = await session.execute(
        select(Membership.tenant_id).where(
            Membership.user_id == user_id, Membership.status == MembershipStatus.APPROVED
        )
    )
    group_ids = list(result.scalars())
    if active_tenant_id is not None and active_tenant_id in group_ids:
        return active_tenant_id
    if len(group_ids) == 1:
        return group_ids[0]
    return None


class TenancyMiddleware(BaseHTTPMiddleware):
    """Inject + enforce the active persona on scoped routes (the firewall)."""

    def __init__(
        self,
        app,
        *,
        principal_source: PrincipalSource | None = None,
        active_persona_header: str = DEFAULT_ACTIVE_PERSONA_HEADER,
        scoped_prefixes: tuple[str, ...] | list[str] | None = None,
        exempt_prefixes: tuple[str, ...] | list[str] = (),
        sessionmaker_provider: Callable[[], async_sessionmaker[AsyncSession]] | None = None,
    ) -> None:
        super().__init__(app)
        self._principal_source: PrincipalSource = (
            principal_source if principal_source is not None else session_principal_source()
        )
        self._active_persona_header = active_persona_header
        self._scoped_prefixes = tuple(scoped_prefixes) if scoped_prefixes else None
        self._exempt_prefixes = tuple(exempt_prefixes)
        self._sessionmaker_provider = sessionmaker_provider or get_sessionmaker

    # -- path classification ------------------------------------------------

    def _is_scoped(self, path: str) -> bool:
        """A path is gated when no positive scoped-list is set (fail-closed)
        or when it falls under one of the configured scoped prefixes."""
        if self._scoped_prefixes is None:
            return True
        return path.startswith(self._scoped_prefixes)

    def _is_exempt(self, path: str) -> bool:
        return bool(self._exempt_prefixes) and path.startswith(self._exempt_prefixes)

    # -- persona resolution -------------------------------------------------

    async def _resolve_active_persona_id(
        self, request: Request, session: AsyncSession, user_id: str
    ) -> str | None:
        """Header (precedence) → ``user_active_persona`` row → ``None``."""
        header_val = request.headers.get(self._active_persona_header)
        if header_val:
            return header_val
        row = await session.get(UserActivePersona, user_id)
        return row.active_persona_id if row is not None else None

    @staticmethod
    async def _load_persona(session: AsyncSession, persona_id: str) -> Persona | None:
        result = await session.execute(select(Persona).where(Persona.persona_id == persona_id))
        return result.scalar_one_or_none()

    async def _resolve_acting_persona(
        self, session: AsyncSession, real_user_id: str
    ) -> Persona | None:
        """The admin account-switch overlay persona for ``real_user_id`` (or None).

        Reads the :class:`~sane_core.tenancy.models.AdminActingPersona` row keyed
        by the caller's REAL user id and loads the persona it points at. This is
        the *sanctioned* switch path (recorded server-side, relative to the real
        identity) — unlike a raw ``X-Active-Persona`` header borrow, it is allowed
        to cross tenants, because the effective tenant follows the switch.
        """
        row = await session.get(AdminActingPersona, real_user_id)
        if row is None:
            return None
        return await self._load_persona(session, row.acting_persona_id)

    # -- request boundary ---------------------------------------------------

    async def dispatch(  # type: ignore[override]  # noqa: PLR0911, PLR0912
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        path = request.url.path
        # CORS preflight and non-scoped routes pass straight through, untouched.
        if request.method == "OPTIONS" or not self._is_scoped(path):
            return await call_next(request)

        maker = self._sessionmaker_provider()
        async with maker() as session:
            principal = await self._principal_source(request, session)
            exempt = self._is_exempt(path)

            if principal is None:
                # No resolvable identity. Exempt routes (auth/login, health)
                # must still work with no principal; every other scoped route
                # requires one.
                if exempt:
                    return await call_next(request)
                return error_response(
                    "persona_required",
                    "No authenticated principal for a tenant-scoped route.",
                    key="sane.error.persona_no_principal",
                )

            request.state.user_id = principal.user_id
            request.state.tenant_id = principal.tenant_id
            request.state.email = principal.email
            request.state.is_sane_admin = principal.is_sane_admin
            request.state.persona_id = None

            # The group comes from the principal source (the session), never
            # from a header. Naming another group is refused, not ignored, so
            # a client can't believe it is working somewhere it isn't.
            named_group = request.headers.get(GROUP_HEADER)
            if named_group and named_group != principal.tenant_id:
                return error_response(
                    "group_forbidden",
                    "This request names a group it isn't working in.",
                    hint=f"A signed-in session works in its active group; {GROUP_HEADER} "
                    "is only for service keys.",
                )

            if principal.tenant_id is None:
                if exempt:
                    return await call_next(request)
                return error_response(
                    "group_required",
                    "Pick a group to work in first.",
                    hint="Set the session's active group.",
                    key="sane.error.group_required",
                    hint_key="sane.error.group_required_hint",
                )

            persona_id = await self._resolve_active_persona_id(request, session, principal.user_id)

            if persona_id is None:
                if exempt:
                    return await call_next(request)
                return error_response(
                    "persona_required",
                    "No active persona for this caller.",
                    hint="Activate a persona (header or user_active_persona row).",
                    key="sane.error.persona_none_active",
                    hint_key="sane.error.persona_none_active_hint",
                )

            persona = await self._load_persona(session, persona_id)
            if persona is None:
                if exempt:
                    return await call_next(request)
                return error_response(
                    "persona_required",
                    f"Active persona {persona_id!r} does not exist.",
                    key="sane.error.persona_missing",
                    params={"persona": persona_id},
                )

            # Foreign-tenant borrow is refused everywhere, exempt or not.
            if persona.tenant_id != principal.tenant_id:
                return error_response(
                    "persona_forbidden",
                    "The requested persona belongs to a different tenant.",
                    key="sane.error.persona_other_tenant",
                )
            # A deactivated persona can't be used, by header or stored row.
            if not persona.active:
                return error_response(
                    "persona_forbidden",
                    "The requested persona is inactive.",
                    key="sane.error.persona_requested_inactive",
                )

            request.state.persona_id = persona.persona_id

            # Record the REAL identity alongside the effective one (drives the
            # admin banner + the switch surface). Real == effective until an
            # admin account-switch overlay is applied below.
            request.state.real_user_id = principal.user_id
            request.state.real_tenant_id = principal.tenant_id
            request.state.real_persona_id = persona.persona_id
            request.state.real_is_admin = principal.is_sane_admin
            request.state.real_email = principal.email
            request.state.acting_as = None

            # Admin account-switch overlay (P4): a sane-admin acting as another
            # persona. Computed relative to the REAL identity (never compounding),
            # and — unlike a header borrow — permitted to cross tenants, with the
            # effective tenant following the switch. The real user id is retained
            # (CF parity) so audit + banner keep pointing at the real operator.
            # The overlay is admin power, so it needs two-step sign-in (while
            # TWO_STEP_REQUIRED_FOR_ADMINS is on); without it the admin works
            # as themselves until they turn it on.
            if principal.is_sane_admin and await two_step_satisfied(
                session, user_id=principal.user_id
            ):
                acting = await self._resolve_acting_persona(session, principal.user_id)
                if acting is not None and acting.persona_id != persona.persona_id:
                    request.state.tenant_id = acting.tenant_id
                    request.state.persona_id = acting.persona_id
                    request.state.acting_as = acting.persona_id

        return await call_next(request)
