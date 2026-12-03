# SPDX-License-Identifier: Apache-2.0
"""Two-step sign-in: an authenticator app (TOTP) plus single-use recovery codes.

How it fits together:

* **Enrolling.** :func:`start_enrollment` makes a TOTP secret (encrypted at
  rest with the connections keys, :mod:`sane_core.connections.crypto`) and
  returns it with an ``otpauth://`` URI for the authenticator app.
  :func:`confirm_enrollment` checks a first code, turns two-step on and returns
  :data:`RECOVERY_CODE_COUNT` recovery codes, shown once; only their SHA-256
  hashes are stored.
* **Signing in.** Every sign-in method opens its session through
  :func:`sane_core.auth.service.create_session`, which leaves the session
  *pending* when the user has two-step on. A pending session is not signed in
  anywhere; :func:`verify_second_step` (behind ``POST
  /api/v1/auth/two-step/verify``) takes a code or a recovery code and
  completes it.
* **Codes.** Six digits, 30-second steps, one step of drift accepted either
  side. The authenticator remembers the step of the last accepted code and
  refuses that step and older ones, so each code works once.
* **Admins.** With ``TWO_STEP_REQUIRED_FOR_ADMINS`` on (always, in
  production), :func:`require_admin_two_step` refuses admin power to an admin
  without two-step with :class:`TwoStepSetupRequiredError`. The access checks
  (:func:`sane_core.access.check_permission`) and the super-admin route guards
  call it.

Every code attempt counts against the ``RATE_LIMIT_TWO_STEP`` limit for the
user (the routes also count it per client IP). Audit events: ``two_step.enable``,
``two_step.disable``, ``two_step.recovery_codes.regenerate``,
``two_step.recovery_code.use`` and ``two_step.sign_in.fail``; none carries a
code or a secret.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime

import pyotp
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.audit.service import record_audit
from sane_core.auth.models import Session, TotpAuthenticator, TwoStepRecoveryCode, User
from sane_core.auth.service import user_has_two_step
from sane_core.config import get_settings
from sane_core.connections import crypto
from sane_core.errors import SaneError
from sane_core.security.ratelimit import hit_rate_limit

TOTP_DIGITS = 6
TOTP_INTERVAL = 30  # seconds per step
TOTP_WINDOW = 1  # steps of clock drift accepted either side
RECOVERY_CODE_COUNT = 10
_RECOVERY_CODE_BYTES = 10  # 80 random bits, 16 base32 characters
RATE_LIMIT_SCOPE = "two_step"

METHOD_TOTP = "totp"
METHOD_RECOVERY_CODE = "recovery_code"


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class TwoStepSetupRequiredError(SaneError):
    """An admin without two-step sign-in tried to use admin power.

    The screens send the person to the two-step section of their account
    page; every route that isn't admin-only still works for them.
    """

    slug = "two_step_setup_required"
    status = 403

    def __init__(self) -> None:
        super().__init__(
            key="sane.error.two_step_setup_required",
            hint="Turn it on under Account, Two-step sign-in.",
        )


class TwoStepCodeInvalidError(SaneError):
    """The code or recovery code was wrong, malformed or already used."""

    slug = "two_step_code_invalid"
    status = 400

    def __init__(self) -> None:
        super().__init__(key="sane.error.two_step_code_invalid")


class TwoStepAlreadyEnabledError(SaneError):
    slug = "two_step_already_enabled"
    status = 409

    def __init__(self) -> None:
        super().__init__(key="sane.error.two_step_already_enabled")


class TwoStepNotEnabledError(SaneError):
    slug = "two_step_not_enabled"
    status = 409

    def __init__(self) -> None:
        super().__init__(key="sane.error.two_step_not_enabled")


class TwoStepNotStartedError(SaneError):
    slug = "two_step_not_started"
    status = 409

    def __init__(self) -> None:
        super().__init__(key="sane.error.two_step_not_started")


class TwoStepDemoAccountError(SaneError):
    """A demo site's shared account can't turn on two-step: it would lock everyone out."""

    slug = "two_step_demo_account"
    status = 409

    def __init__(self) -> None:
        super().__init__(key="sane.error.two_step_demo_account")


class TwoStepSignInExpiredError(SaneError):
    """No sign-in is waiting for a second step (none, expired, or already done)."""

    slug = "two_step_sign_in_expired"
    status = 401

    def __init__(self) -> None:
        super().__init__(key="sane.error.two_step_sign_in_expired")


# ---------------------------------------------------------------------------
# TOTP
# ---------------------------------------------------------------------------


def _now() -> float:
    """The current Unix time (a seam for tests)."""
    return time.time()


def current_step(now: float | None = None) -> int:
    """The TOTP time step for ``now`` (default: the current time)."""
    return int((now if now is not None else _now()) // TOTP_INTERVAL)


def _totp(secret: str) -> pyotp.TOTP:
    return pyotp.TOTP(secret, digits=TOTP_DIGITS, interval=TOTP_INTERVAL)


def _normalize_totp(code: str) -> str | None:
    cleaned = "".join(code.split())
    if len(cleaned) != TOTP_DIGITS or not cleaned.isdigit():
        return None
    return cleaned


def _accept_totp(authenticator: TotpAuthenticator, code: str) -> bool:
    """Check ``code`` against the authenticator; remember its step when it matches.

    A code from the current step or one either side matches, but never one
    from the step of the last accepted code or earlier: that is the replay
    guard. The caller flushes.
    """
    cleaned = _normalize_totp(code)
    if cleaned is None:
        return False
    totp = _totp(crypto.decrypt(authenticator.encrypted_secret, authenticator.key_version))
    now_step = current_step()
    last = authenticator.last_used_step
    for step in range(now_step - TOTP_WINDOW, now_step + TOTP_WINDOW + 1):
        if last is not None and step <= last:
            continue
        if hmac.compare_digest(totp.generate_otp(step), cleaned):
            authenticator.last_used_step = step
            return True
    return False


# ---------------------------------------------------------------------------
# Recovery codes
# ---------------------------------------------------------------------------


def _new_recovery_code() -> str:
    raw = base64.b32encode(secrets.token_bytes(_RECOVERY_CODE_BYTES)).decode("ascii").lower()
    return "-".join(raw[i : i + 4] for i in range(0, len(raw), 4))


def _normalize_recovery_code(code: str) -> str:
    return "".join(ch for ch in code.lower() if ch.isalnum())


def hash_recovery_code(code: str) -> str:
    """SHA-256 of the normalized code (case, dashes and spaces don't matter)."""
    return hashlib.sha256(_normalize_recovery_code(code).encode("ascii", "replace")).hexdigest()


async def _replace_recovery_codes(db: AsyncSession, user: User) -> list[str]:
    await db.execute(delete(TwoStepRecoveryCode).where(TwoStepRecoveryCode.user_id == user.id))
    codes = [_new_recovery_code() for _ in range(RECOVERY_CODE_COUNT)]
    db.add_all(TwoStepRecoveryCode(user_id=user.id, code_hash=hash_recovery_code(c)) for c in codes)
    await db.flush()
    return codes


async def _use_recovery_code(db: AsyncSession, user: User, code: str) -> bool:
    result = await db.execute(
        select(TwoStepRecoveryCode).where(
            TwoStepRecoveryCode.user_id == user.id,
            TwoStepRecoveryCode.code_hash == hash_recovery_code(code),
            TwoStepRecoveryCode.used_at.is_(None),
        )
    )
    row = result.scalar_one_or_none()
    if row is None:
        return False
    row.used_at = datetime.now(UTC)
    await db.flush()
    await record_audit(
        db, action="two_step.recovery_code.use", actor=user, target_kind="user", target_id=user.id
    )
    return True


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------


async def get_authenticator(db: AsyncSession, user_id: str) -> TotpAuthenticator | None:
    result = await db.execute(select(TotpAuthenticator).where(TotpAuthenticator.user_id == user_id))
    return result.scalar_one_or_none()


@dataclass(frozen=True)
class TwoStepStatus:
    enabled: bool
    recovery_codes_left: int
    #: Whether this user must have two-step for admin routes (an admin, with
    #: ``TWO_STEP_REQUIRED_FOR_ADMINS`` on). A group admin shows ``False`` here
    #: until they use an admin route; the screens send them over then.
    required: bool


async def get_status(db: AsyncSession, user: User) -> TwoStepStatus:
    enabled = await user_has_two_step(db, user.id)
    left = 0
    if enabled:
        result = await db.execute(
            select(func.count())
            .select_from(TwoStepRecoveryCode)
            .where(TwoStepRecoveryCode.user_id == user.id, TwoStepRecoveryCode.used_at.is_(None))
        )
        left = int(result.scalar_one())
    required = admins_must_use_two_step() and user.is_sane_admin
    return TwoStepStatus(enabled=enabled, recovery_codes_left=left, required=required)


# ---------------------------------------------------------------------------
# Enrolling, turning off, recovery codes
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Enrollment:
    secret: str  # base32, shown once to type into the app
    otpauth_uri: str


async def start_enrollment(db: AsyncSession, user: User, *, issuer: str) -> Enrollment:
    """Make a new secret for ``user`` (replacing an unconfirmed one).

    ``issuer`` is the app's name, which the authenticator app shows beside
    the account. Two-step is not on until :func:`confirm_enrollment`.
    """
    if await is_demo_account(db, user.id):
        raise TwoStepDemoAccountError
    authenticator = await get_authenticator(db, user.id)
    if authenticator is not None and authenticator.is_confirmed:
        raise TwoStepAlreadyEnabledError
    secret = pyotp.random_base32()
    ciphertext, key_version = crypto.encrypt_versioned(secret)
    if authenticator is None:
        authenticator = TotpAuthenticator(user_id=user.id)
        db.add(authenticator)
    authenticator.encrypted_secret = ciphertext
    authenticator.key_version = key_version
    authenticator.last_used_step = None
    await db.flush()
    uri = _totp(secret).provisioning_uri(name=user.email, issuer_name=issuer)
    return Enrollment(secret=secret, otpauth_uri=uri)


async def confirm_enrollment(db: AsyncSession, user: User, *, code: str) -> list[str]:
    """Turn two-step on with a first code; return the recovery codes (shown once)."""
    hit_rate_limit(RATE_LIMIT_SCOPE, f"user:{user.id}")
    authenticator = await get_authenticator(db, user.id)
    if authenticator is None:
        raise TwoStepNotStartedError
    if authenticator.is_confirmed:
        raise TwoStepAlreadyEnabledError
    if not _accept_totp(authenticator, code):
        raise TwoStepCodeInvalidError
    authenticator.confirmed_at = datetime.now(UTC)
    codes = await _replace_recovery_codes(db, user)
    await record_audit(
        db, action="two_step.enable", actor=user, target_kind="user", target_id=user.id
    )
    return codes


async def _confirmed_authenticator(db: AsyncSession, user: User) -> TotpAuthenticator:
    authenticator = await get_authenticator(db, user.id)
    if authenticator is None or not authenticator.is_confirmed:
        raise TwoStepNotEnabledError
    return authenticator


async def _check_code(
    db: AsyncSession,
    user: User,
    authenticator: TotpAuthenticator,
    *,
    code: str | None,
    recovery_code: str | None,
) -> str:
    """Accept a TOTP code or a recovery code; return which one, or raise."""
    hit_rate_limit(RATE_LIMIT_SCOPE, f"user:{user.id}")
    if code is not None and _accept_totp(authenticator, code):
        await db.flush()
        return METHOD_TOTP
    if recovery_code is not None and await _use_recovery_code(db, user, recovery_code):
        return METHOD_RECOVERY_CODE
    raise TwoStepCodeInvalidError


async def disable(
    db: AsyncSession, user: User, *, code: str | None = None, recovery_code: str | None = None
) -> None:
    """Turn two-step off, with a current code or a recovery code."""
    authenticator = await _confirmed_authenticator(db, user)
    method = await _check_code(db, user, authenticator, code=code, recovery_code=recovery_code)
    await db.delete(authenticator)
    await db.execute(delete(TwoStepRecoveryCode).where(TwoStepRecoveryCode.user_id == user.id))
    await db.flush()
    await record_audit(
        db,
        action="two_step.disable",
        actor=user,
        target_kind="user",
        target_id=user.id,
        details={"method": method},
    )


async def regenerate_recovery_codes(db: AsyncSession, user: User, *, code: str) -> list[str]:
    """Replace every recovery code (a current authenticator code is needed)."""
    authenticator = await _confirmed_authenticator(db, user)
    await _check_code(db, user, authenticator, code=code, recovery_code=None)
    codes = await _replace_recovery_codes(db, user)
    await record_audit(
        db,
        action="two_step.recovery_codes.regenerate",
        actor=user,
        target_kind="user",
        target_id=user.id,
    )
    return codes


# ---------------------------------------------------------------------------
# The second step of sign-in
# ---------------------------------------------------------------------------


async def verify_second_step(
    db: AsyncSession,
    session: Session,
    *,
    code: str | None = None,
    recovery_code: str | None = None,
) -> str:
    """Check the second step for a pending ``session``; return the method used.

    Raises :class:`TwoStepSignInExpiredError` when the user no longer has
    two-step on (they turned it off meanwhile: sign in again), and
    :class:`TwoStepCodeInvalidError` for a wrong code. The caller records the
    failure and completes the session on success.
    """
    user = session.user
    authenticator = await get_authenticator(db, user.id)
    if authenticator is None or not authenticator.is_confirmed:
        raise TwoStepSignInExpiredError
    return await _check_code(db, user, authenticator, code=code, recovery_code=recovery_code)


async def record_failed_second_step(db: AsyncSession, user: User, *, method: str) -> None:
    await record_audit(
        db,
        action="two_step.sign_in.fail",
        actor=user,
        target_kind="user",
        target_id=user.id,
        details={"method": method},
    )


# ---------------------------------------------------------------------------
# Admins
# ---------------------------------------------------------------------------


def admins_must_use_two_step() -> bool:
    """Whether admin-only routes need two-step (``TWO_STEP_REQUIRED_FOR_ADMINS``).

    Always true in production: Settings refuses to start with it off there.
    """
    return get_settings().two_step_required_for_admins


async def is_demo_account(db: AsyncSession, user_id: str) -> bool:
    """Whether this is one of the demo seed's users on a demo site (``DEMO`` on).

    Everyone shares those accounts and the reset deletes them, so they
    neither need nor may turn on two-step sign-in.
    """
    if not get_settings().demo:
        return False
    from sane_core.demo.models import DemoMark, DemoMarkKind  # noqa: PLC0415 — import cycle

    found = await db.execute(
        select(DemoMark.id).where(DemoMark.kind == DemoMarkKind.USER, DemoMark.target_id == user_id)
    )
    return found.first() is not None


async def two_step_satisfied(db: AsyncSession, *, user_id: str) -> bool:
    """Whether this user may use admin power as far as two-step goes.

    True when ``TWO_STEP_REQUIRED_FOR_ADMINS`` is off (test and development
    only), the user has two-step on, or the user is a demo site's shared
    demo account (:func:`is_demo_account`).
    """
    if not admins_must_use_two_step():
        return True
    if await user_has_two_step(db, user_id):
        return True
    return await is_demo_account(db, user_id)


async def require_admin_two_step(db: AsyncSession, *, user_id: str) -> None:
    """Raise :class:`TwoStepSetupRequiredError` unless :func:`two_step_satisfied`."""
    if not await two_step_satisfied(db, user_id=user_id):
        raise TwoStepSetupRequiredError
