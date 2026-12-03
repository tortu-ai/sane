# SPDX-License-Identifier: Apache-2.0
"""The admin account-switch HTTP surface (P4).

Promoted + generalized from CareerForge's ``cf/api/v1/cf/auth.py`` switch
endpoints. A sane-admin can *act as* another persona; the switch is always
computed **relative to the real signed-in identity** and **never compounds** an
already-active switch — exactly CF's ``/switch`` semantics, re-expressed on the
substrate's :class:`~sane_core.tenancy.models.Persona` model instead of CF's
``AppUser``.

Mechanics
---------
* The firewall (:class:`~sane_core.tenancy.middleware.TenancyMiddleware`)
  resolves the caller's REAL persona and stashes ``real_user_id`` /
  ``real_tenant_id`` / ``real_persona_id`` / ``real_is_admin`` / ``real_email``
  on ``request.state``, then applies any recorded
  :class:`~sane_core.tenancy.models.AdminActingPersona` overlay so the effective
  ``tenant_id`` / ``persona_id`` follow the switch.
* ``POST /switch`` writes that overlay, keyed by the REAL user id (so a second
  switch overwrites — never chains — the first).
* ``POST /switch/clear`` deletes it (back to the real persona).
* ``GET /me`` returns the effective + real identity for the admin banner.
* ``GET /admin/personas`` lists switch targets.

Every mutating/admin route guards on ``request.state.real_is_admin`` — the REAL
identity — so an admin who is currently acting-as someone else can still switch
again or clear. The real admin also needs two-step sign-in (while
``TWO_STEP_REQUIRED_FOR_ADMINS`` is on), else ``two_step_setup_required``.
Guards *return* an error response (never raise), so the ``get_db`` session
commits cleanly (the commit-before-raise convention, P6).
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import select
from starlette.responses import JSONResponse

from sane_core.auth.two_step import TwoStepSetupRequiredError, two_step_satisfied
from sane_core.deps import DbSession
from sane_core.tenancy.errors import error_response
from sane_core.tenancy.models import AdminActingPersona, Persona


class SwitchPersonaInput(BaseModel):
    """Body for ``POST /switch`` — the persona to act as."""

    target_persona_id: str


async def _admin_guard(request: Request, db: DbSession) -> JSONResponse | None:
    """403 unless the caller's REAL identity is a sane-admin with two-step sign-in.

    ``admin_required`` for a non-admin; ``two_step_setup_required`` for an
    admin who hasn't turned two-step on.
    """
    if not getattr(request.state, "real_is_admin", False):
        return error_response(
            "admin_required", "Admin access required.", key="sane.error.admin_required"
        )
    if not await two_step_satisfied(db, user_id=request.state.real_user_id):
        exc = TwoStepSetupRequiredError()
        return error_response(
            exc.slug,
            str(exc),
            hint=exc.hint,
            key=exc.key,
            hint_key="sane.error.two_step_setup_required_hint",
        )
    return None


def _persona_dict(p: Persona) -> dict:
    return {
        "persona_id": p.persona_id,
        "tenant_id": p.tenant_id,
        "display_name": p.display_name,
        "active": p.active,
    }


def build_tenancy_admin_router() -> APIRouter:
    """Build the admin account-switch router (mount it under a scoped prefix).

    Returned as a factory (rather than a module-level singleton) so a
    distribution mounts it explicitly — e.g.
    ``create_sane_app(extra_routers=[build_tenancy_admin_router()], enable_tenancy=True)``
    under a prefix the firewall's ``scoped_prefixes`` covers.
    """
    router = APIRouter()

    @router.get("/me", summary="Effective + real identity for the admin banner")
    async def me(request: Request) -> dict:
        st = request.state
        return {
            "user_id": st.user_id,
            "tenant_id": st.tenant_id,
            "persona_id": st.persona_id,
            "is_sane_admin": getattr(st, "is_sane_admin", False),
            "real_user_id": getattr(st, "real_user_id", st.user_id),
            "real_tenant_id": getattr(st, "real_tenant_id", st.tenant_id),
            "real_persona_id": getattr(st, "real_persona_id", st.persona_id),
            "real_is_admin": getattr(st, "real_is_admin", False),
            "acting_as": getattr(st, "acting_as", None),
        }

    @router.post("/switch", summary="Admin: act as another persona", response_model=None)
    async def switch(
        request: Request, db: DbSession, body: SwitchPersonaInput
    ) -> dict | JSONResponse:
        if (guard := await _admin_guard(request, db)) is not None:
            return guard

        target = await db.get(Persona, body.target_persona_id)
        if target is None:
            return error_response(
                "persona_not_found", "No such persona.", key="sane.error.persona_not_found"
            )
        if not target.active:
            return error_response(
                "persona_forbidden",
                "Cannot switch into an inactive persona.",
                key="sane.error.persona_switch_inactive",
            )

        # Always relative to the REAL identity, never compounding an active
        # switch: the overlay row is keyed by real_user_id and rewritten wholesale.
        real_user_id = request.state.real_user_id
        row = await db.get(AdminActingPersona, real_user_id)
        if row is None:
            db.add(
                AdminActingPersona(real_user_id=real_user_id, acting_persona_id=target.persona_id)
            )
        else:
            row.acting_persona_id = target.persona_id
        await db.commit()
        return {"acting_as": _persona_dict(target)}

    @router.post("/switch/clear", summary="Admin: clear the active switch", response_model=None)
    async def switch_clear(request: Request, db: DbSession) -> dict | JSONResponse:
        if (guard := await _admin_guard(request, db)) is not None:
            return guard
        row = await db.get(AdminActingPersona, request.state.real_user_id)
        if row is not None:
            await db.delete(row)
            await db.commit()
        return {"acting_as": None}

    @router.get(
        "/admin/personas", summary="Admin: list switch-target personas", response_model=None
    )
    async def list_personas(request: Request, db: DbSession) -> dict | JSONResponse:
        if (guard := await _admin_guard(request, db)) is not None:
            return guard
        rows = (await db.execute(select(Persona).order_by(Persona.persona_id))).scalars().all()
        return {"items": [_persona_dict(p) for p in rows], "total": len(rows)}

    return router
