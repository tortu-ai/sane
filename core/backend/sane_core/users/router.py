# SPDX-License-Identifier: Apache-2.0
"""A user's own data: ``GET /auth/me/export`` and ``POST /auth/me/delete``.

Mounted under ``/api/v1/auth`` beside ``/me``. Both need a signed-in user
and are rate-limited (``RATE_LIMIT_ACCOUNT_EXPORT``,
``RATE_LIMIT_ACCOUNT_DELETE``).

* The export is a JSON download of everything every registered source keeps
  about the caller (see :mod:`sane_core.users.data`), without secrets.
* "Delete my data" runs every registered eraser, soft-deletes the account
  (every session ends) and clears the session cookie. The caller confirms by
  sending their account's email as ``confirm``.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from sane_core.audit.service import record_audit
from sane_core.auth.deps import SESSION_COOKIE_NAME, CurrentUser
from sane_core.config import get_settings
from sane_core.deps import DbSession
from sane_core.errors import SaneError
from sane_core.security.ratelimit import rate_limit
from sane_core.users.data import export_user_data
from sane_core.users.service import delete_my_data

router = APIRouter()


class ConfirmationMismatchError(SaneError):
    """The ``confirm`` field isn't the account's email."""

    slug = "confirmation_mismatch"
    status = 422


class DeleteMyDataRequest(BaseModel):
    """Body of ``POST /auth/me/delete``."""

    model_config = ConfigDict(extra="forbid")

    confirm: str = Field(
        ...,
        max_length=255,
        description="The account's email, typed again to confirm.",
    )


class DeleteMyDataResult(BaseModel):
    """What ``POST /auth/me/delete`` did."""

    deleted: bool = True
    erased: dict[str, int] = Field(description="Rows removed or soft-deleted, per source.")
    kept: list[str] = Field(description="Sources whose rows are kept (see the export).")


@router.get(
    "/me/export",
    summary="Download everything Sane and this app keep about you",
    dependencies=[Depends(rate_limit("account.export"))],
)
async def export_me(user: CurrentUser, db: DbSession) -> JSONResponse:
    """Return the caller's data from every registered source as a JSON file.

    Password hashes, session and sign-in tokens, connection credentials and
    API key hashes are never in it; each source lists what it left out.
    """
    data = await export_user_data(db, user)
    await record_audit(
        db,
        action="user.data.export",
        actor=user,
        target_kind="user",
        target_id=user.id,
        details={"sources": len(data["sources"])},
    )
    filename = f"sane-data-{datetime.now(UTC):%Y-%m-%d}.json"
    return JSONResponse(
        data,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/me/delete",
    response_model=DeleteMyDataResult,
    summary="Delete your data and your account",
    dependencies=[Depends(rate_limit("account.delete"))],
)
async def delete_me(
    payload: DeleteMyDataRequest, response: Response, user: CurrentUser, db: DbSession
) -> DeleteMyDataResult:
    """Erase the caller's data in every registered source, then delete the account.

    ``confirm`` must be the account's email (any case); anything else is a
    422 ``confirmation_mismatch`` and nothing changes. On success every
    session ends and the session cookie is cleared.
    """
    if payload.confirm.strip().lower() != user.email.lower():
        msg = "Type your account's email to confirm."
        raise ConfirmationMismatchError(msg)
    result = await delete_my_data(db, user)
    settings = get_settings()
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
    )
    return DeleteMyDataResult(erased=result.erased, kept=list(result.kept))
