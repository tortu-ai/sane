# SPDX-License-Identifier: Apache-2.0
"""Two-step sign-in routes, mounted at ``/api/v1/auth/two-step``.

- ``GET    /``                  is two-step on, and how many recovery codes are left
- ``POST   /enroll``            start: a new secret and its ``otpauth://`` link
- ``POST   /enroll/confirm``    turn it on with a first code; returns recovery codes
- ``POST   /recovery-codes``    replace the recovery codes (needs a current code)
- ``POST   /disable``           turn it off (a current code or a recovery code)
- ``POST   /verify``            the second step of sign-in, for a pending session

Every route that takes a code is rate limited per client IP here and per
user in :mod:`sane_core.auth.two_step` (``RATE_LIMIT_TWO_STEP``). See that
module for how the pieces fit together.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response, status

from sane_core.auth import two_step
from sane_core.auth.deps import SESSION_COOKIE_NAME, CurrentUser, set_session_cookie
from sane_core.auth.schemas import (
    RecoveryCodesOut,
    TotpCode,
    TwoStepCode,
    TwoStepEnrollmentOut,
    TwoStepStatusOut,
    UserPublic,
)
from sane_core.auth.service import complete_two_step_session, get_pending_session_by_token
from sane_core.database import commit_before_raise
from sane_core.deps import DbSession
from sane_core.security.ratelimit import rate_limit

router = APIRouter()

_limited = [Depends(rate_limit(two_step.RATE_LIMIT_SCOPE))]


@router.get("", response_model=TwoStepStatusOut, summary="Two-step sign-in status")
async def get_status(user: CurrentUser, db: DbSession) -> TwoStepStatusOut:
    found = await two_step.get_status(db, user)
    return TwoStepStatusOut(
        enabled=found.enabled,
        recovery_codes_left=found.recovery_codes_left,
        required=found.required,
    )


@router.post(
    "/enroll",
    response_model=TwoStepEnrollmentOut,
    summary="Start turning on two-step sign-in",
)
async def enroll(user: CurrentUser, request: Request, db: DbSession) -> TwoStepEnrollmentOut:
    """Make a secret for the authenticator app. Starting again replaces it.

    The app's name (the FastAPI title) is the issuer the authenticator shows.
    Two-step isn't on until ``/enroll/confirm`` takes a code.
    """
    enrollment = await two_step.start_enrollment(db, user, issuer=request.app.title)
    return TwoStepEnrollmentOut(secret=enrollment.secret, otpauth_uri=enrollment.otpauth_uri)


@router.post(
    "/enroll/confirm",
    response_model=RecoveryCodesOut,
    summary="Turn on two-step sign-in with a first code",
    dependencies=_limited,
)
async def confirm(payload: TotpCode, user: CurrentUser, db: DbSession) -> RecoveryCodesOut:
    codes = await two_step.confirm_enrollment(db, user, code=payload.code)
    return RecoveryCodesOut(recovery_codes=codes)


@router.post(
    "/recovery-codes",
    response_model=RecoveryCodesOut,
    summary="Replace the recovery codes",
    dependencies=_limited,
)
async def regenerate(payload: TotpCode, user: CurrentUser, db: DbSession) -> RecoveryCodesOut:
    codes = await two_step.regenerate_recovery_codes(db, user, code=payload.code)
    return RecoveryCodesOut(recovery_codes=codes)


@router.post(
    "/disable",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Turn off two-step sign-in",
    dependencies=_limited,
)
async def disable(payload: TwoStepCode, user: CurrentUser, db: DbSession) -> Response:
    await two_step.disable(db, user, code=payload.code, recovery_code=payload.recovery_code)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/verify",
    response_model=UserPublic,
    summary="The second step of sign-in",
    dependencies=_limited,
)
async def verify(
    payload: TwoStepCode,
    response: Response,
    db: DbSession,
    session_cookie: Annotated[str | None, Cookie(alias=SESSION_COOKIE_NAME)] = None,
) -> UserPublic:
    """Complete a sign-in that is waiting for its second step.

    Takes the pending session's cookie and a code (or a recovery code). On
    success the session is signed in with a new token in the cookie. A
    wrong code is ``two_step_code_invalid`` (400) and is audited; no pending
    sign-in (none, expired, already done) is ``two_step_sign_in_expired``
    (401): start over at sign-in.
    """
    session = None
    if session_cookie:
        session = await get_pending_session_by_token(db, session_cookie)
    if session is None:
        raise two_step.TwoStepSignInExpiredError
    try:
        await two_step.verify_second_step(
            db, session, code=payload.code, recovery_code=payload.recovery_code
        )
    except two_step.TwoStepCodeInvalidError as exc:
        method = two_step.METHOD_TOTP if payload.code else two_step.METHOD_RECOVERY_CODE
        await two_step.record_failed_second_step(db, session.user, method=method)
        await commit_before_raise(db, exc)
    raw_token = await complete_two_step_session(db, session)
    set_session_cookie(response, raw_token)
    return UserPublic.model_validate(session.user)
