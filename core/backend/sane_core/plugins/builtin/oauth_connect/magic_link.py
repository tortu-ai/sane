# SPDX-License-Identifier: Apache-2.0
"""Magic-link token service + rate limiter + route handlers.

Part of the oauth-connect plugin (moved from ``sane_core.auth``); the
email delivery providers stay in ``sane_core.auth.email``.

Per data-model.md:
- Raw token = ``secrets.token_hex(32)`` (64 hex chars).
- DB stores only SHA-256 of the raw token (Constitution III pattern).
- 15-minute expiry (configurable via ``MAGIC_LINK_EXPIRE_MINUTES``).
- Issuing a new token marks any prior unexpired tokens for the same email
  as used — newest-wins, Slack/Notion pattern (FR-006).
- Consumption is atomic: a single ``UPDATE`` filters on ``used_at IS NULL
  AND expires_at > now()`` and reports whether any row was updated.

Per FR-013 the request endpoint sliding-window rate-limits ≤5 per email
per rolling hour and ≤20 per source IP per rolling hour. On exceedance
the response is byte-identical to the success response (no Retry-After,
no timing distinguisher) and the exceedance is logged WITHOUT the email.

Sign-in events log per FR-011: ``auth.login method=magic_link
outcome=ok|refused user_id=<id|null>`` — never the raw token.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
import threading
import time
from collections import deque
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.email import MagicLinkProvider, get_magic_link_provider
from sane_core.auth.models import MagicLinkToken
from sane_core.auth.router import sign_in_response
from sane_core.auth.schemas import (
    MagicLinkRequest,
    MagicLinkRequested,
    MagicLinkVerify,
    SignInResult,
    TwoStepChallenge,
    UserPublic,
)
from sane_core.auth.service import (
    AccountDeletedError,
    create_session,
    get_or_create_user_by_verified_email,
)
from sane_core.auth.signup import SignupNotAllowedError
from sane_core.config import Settings, get_settings
from sane_core.deps import DbSession
from sane_core.security.ratelimit import client_ip, rate_limit

logger = logging.getLogger(__name__)

router = APIRouter()

# Neutral response body — identical for success, rate-limited, and
# delivery-failed cases per FR-009 / FR-013.
NEUTRAL_REQUESTED_DETAIL = "If that address can sign in, a link is on its way."

# Generic refusal for verify failures — one message for unknown / expired
# / already-used tokens.
VERIFY_REFUSED_DETAIL = "This sign-in link is expired or has already been used."


# ---------------------------------------------------------------------------
# Token helpers
# ---------------------------------------------------------------------------


def _normalize_email(email: str) -> str:
    """Return canonical lowercase form. Mirrors :mod:`sane_core.auth.service`."""
    return email.strip().lower()


def _hash_token(raw: str) -> str:
    """Return SHA-256 hex of the raw token."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _generate_raw_token() -> str:
    """Return a 64-hex token suitable for use as the link credential."""
    return secrets.token_hex(32)


# ---------------------------------------------------------------------------
# Token service
# ---------------------------------------------------------------------------


async def issue_token(
    db: AsyncSession,
    *,
    email: str,
    settings: Settings | None = None,
) -> tuple[MagicLinkToken, str]:
    """Issue a fresh magic-link token for ``email`` and return ``(row, raw)``.

    Side effect: marks any prior unexpired token for the same email as
    used (one live link at a time per FR-006). The atomic claim on verify
    treats ``used_at IS NULL`` as the sole "valid" predicate, so flipping
    ``used_at`` here is sufficient invalidation.
    """
    cfg = settings if settings is not None else get_settings()
    normalized = _normalize_email(email)
    now = datetime.now(UTC)

    # Invalidate any prior unexpired tokens for this email — newest wins.
    invalidate_stmt = (
        update(MagicLinkToken)
        .where(MagicLinkToken.email == normalized)
        .where(MagicLinkToken.used_at.is_(None))
        .where(MagicLinkToken.expires_at > now)
        .values(used_at=now)
    )
    await db.execute(invalidate_stmt)

    raw = _generate_raw_token()
    row = MagicLinkToken(
        email=normalized,
        token_hash=_hash_token(raw),
        expires_at=now + timedelta(minutes=cfg.magic_link_expire_minutes),
    )
    db.add(row)
    await db.flush()
    return row, raw


async def claim_token(db: AsyncSession, *, raw_token: str) -> str | None:
    """Consume ``raw_token`` atomically and return the linked email or None.

    Returns the email if the token was valid (unknown / expired / used →
    None — the caller maps all three to the same refusal message). The
    update is a single ``UPDATE ... WHERE used_at IS NULL AND expires_at >
    now()`` per data-model.md so concurrent verifications race cleanly:
    the loser sees zero rows affected and is treated as a reused token.
    """
    token_hash = _hash_token(raw_token)
    now = datetime.now(UTC)
    stmt = (
        update(MagicLinkToken)
        .where(MagicLinkToken.token_hash == token_hash)
        .where(MagicLinkToken.used_at.is_(None))
        .where(MagicLinkToken.expires_at > now)
        .values(used_at=now)
        .returning(MagicLinkToken.email)
    )
    result = await db.execute(stmt)
    row = result.first()
    if row is None:
        return None
    return row[0]


# ---------------------------------------------------------------------------
# Rate limiter — FR-013 (≤5 per email / ≤20 per IP per rolling hour)
# ---------------------------------------------------------------------------


class _SlidingWindow:
    """A per-process sliding-window rate limiter.

    Keyed by an opaque string (email or IP). Holds a deque of issuance
    timestamps per key; on check we pop entries older than the window and
    compare the remainder to the limit.

    Thread-safe (a single ``threading.Lock`` for the whole map). Async
    callers don't strictly need this in pytest's single-thread loop, but
    the lock keeps prod safe under Uvicorn's worker threads.
    """

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check_and_record(self, *, key: str, limit: int, window_seconds: float) -> bool:
        """Record an event and return True if within the limit, False if over.

        Always records the event — exceeding the limit doesn't stop the
        counter from advancing. This is the simplest semantics that
        prevents a rate-limited attacker from waiting out exactly one
        slot at a time.
        """
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            bucket.append(now)
            return len(bucket) <= limit

    def reset(self) -> None:
        """Drop all counters — used by tests."""
        with self._lock:
            self._buckets.clear()


_email_limiter = _SlidingWindow()
_ip_limiter = _SlidingWindow()


def reset_rate_limiters() -> None:
    """Public entrypoint for tests that need a fresh window."""
    _email_limiter.reset()
    _ip_limiter.reset()


def _check_rate_limits(
    *,
    email: str,
    client_ip: str | None,
    settings: Settings,
) -> str | None:
    """Run both windows and return the reason string if either exceeded.

    Returns ``"email_quota"`` or ``"ip_quota"`` on exceedance, ``None``
    otherwise. Both windows are always advanced even on exceedance so a
    flood from one source stays counted.
    """
    window_seconds = float(settings.magic_link_rate_window_minutes * 60)
    email_ok = _email_limiter.check_and_record(
        key=f"email:{email}",
        limit=settings.magic_link_rate_limit_per_email,
        window_seconds=window_seconds,
    )
    ip_key = client_ip or "unknown"
    ip_ok = _ip_limiter.check_and_record(
        key=f"ip:{ip_key}",
        limit=settings.magic_link_rate_limit_per_ip,
        window_seconds=window_seconds,
    )
    if not email_ok:
        return "email_quota"
    if not ip_ok:
        return "ip_quota"
    return None


# ---------------------------------------------------------------------------
# Sign-in event logging — FR-011
# ---------------------------------------------------------------------------


def _log_login(outcome: str, user_id: str | None) -> None:
    """Emit the canonical sign-in event. Never includes raw tokens."""
    logger.info(
        "auth.login method=magic_link outcome=%s user_id=%s",
        outcome,
        user_id if user_id is not None else "null",
    )


def _log_rate_limited(reason: str) -> None:
    """Record FR-013 exceedance without exposing the email value."""
    logger.info("auth.magic_link.rate_limited reason=%s", reason)


def _log_delivery_failure(exc: BaseException) -> None:
    """Record delivery failure with the exception type only (no email, no token)."""
    logger.warning("auth.magic_link.delivery_failed error_type=%s", type(exc).__name__)


# ---------------------------------------------------------------------------
# Link composition
# ---------------------------------------------------------------------------


def _build_link(settings: Settings, raw_token: str) -> str:
    """Return the absolute URL the visitor will click in the email.

    The verify route lives on the frontend at ``/auth/verify?token=...``;
    the frontend POSTs the token to the backend's verify endpoint so the
    secret never lands in backend access logs after the first hop.

    The base comes from configuration (the first ALLOWED_ORIGINS entry, the
    frontend's own origin), never from the request: the Host header is
    attacker-controlled, so a link built from it could send a victim's token
    to another site.
    """
    origins = settings.cors_origins
    if not origins:
        msg = "ALLOWED_ORIGINS must name the frontend's origin to build magic links"
        raise RuntimeError(msg)
    base = origins[0].rstrip("/")
    return f"{base}/auth/verify?token={raw_token}"


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


def _require_enabled(settings: Settings) -> None:
    """Raise 404 if the magic-link method is disabled."""
    if not settings.magic_link_effectively_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")


@router.post(
    "/magic-link/request",
    response_model=MagicLinkRequested,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Request a magic-link sign-in URL",
    dependencies=[Depends(rate_limit("magic_link_request"))],
)
async def request_link(
    payload: MagicLinkRequest,
    request: Request,
    db: DbSession,
) -> MagicLinkRequested:
    """Always-202 neutral response per FR-009.

    On the per-email / per-IP hourly windows (FR-013) the response is
    byte-identical to the success response (no ``Retry-After``); exceedance
    is logged server-side without the email value. Separately, the app-wide
    per-IP burst limit (``RATE_LIMIT_MAGIC_LINK_REQUEST``) answers 429: it
    counts by IP only, so it says nothing about any address.
    """
    settings = get_settings()
    _require_enabled(settings)

    email = _normalize_email(payload.email)
    reason = _check_rate_limits(email=email, client_ip=client_ip(request), settings=settings)
    if reason is not None:
        _log_rate_limited(reason)
        return MagicLinkRequested(detail=NEUTRAL_REQUESTED_DETAIL)

    # Issue + send. Any provider failure is logged and swallowed — the
    # visitor still sees the neutral 202 (FR-009 / FR-013).
    try:
        _row, raw_token = await issue_token(db, email=email, settings=settings)
        link = _build_link(settings, raw_token)
        provider: MagicLinkProvider = get_magic_link_provider(settings)
        await provider.send(email, link)
    except Exception as exc:
        _log_delivery_failure(exc)

    return MagicLinkRequested(detail=NEUTRAL_REQUESTED_DETAIL)


@router.post(
    "/magic-link/verify",
    response_model=SignInResult,
    summary="Consume a magic-link token and open a session",
    dependencies=[Depends(rate_limit("magic_link_verify"))],
)
async def verify_link(
    payload: MagicLinkVerify,
    response: Response,
    request: Request,
    db: DbSession,
    user_agent: Annotated[str | None, Header()] = None,
) -> UserPublic | TwoStepChallenge:
    """Atomically claim ``payload.token``; on success open a session.

    Returns the standard neutral 401 on any failure (unknown / expired /
    already used). Disabled method → 404. A new account the sign-up gate
    refuses is ``signup_not_allowed`` (403), and a deleted account is
    ``account_deleted`` (403): the link proved the email, so only its owner
    learns either. The verify page turns ``account_deleted`` into a redirect
    to ``/login?notice=account_deleted``, as the OAuth callback does. With
    two-step on, the answer is ``{"two_step_required": true}`` and the session
    waits for its second step.
    """
    settings = get_settings()
    _require_enabled(settings)

    refused = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=VERIFY_REFUSED_DETAIL,
    )
    email = await claim_token(db, raw_token=payload.token)
    if email is None:
        _log_login("refused", None)
        raise refused

    try:
        user, _created = await get_or_create_user_by_verified_email(db, email=email)
    except (SignupNotAllowedError, AccountDeletedError):
        # The link proved the email, so only its owner learns the answer.
        _log_login("refused", None)
        raise
    session, raw_session = await create_session(
        db,
        user=user,
        user_agent=user_agent,
        ip_address=client_ip(request),
    )
    _log_login("ok", user.id)
    return sign_in_response(response, user=user, session=session, raw_token=raw_session)


# Re-export so callers don't have to dig — used by the conftest cleanup.
__all__ = [
    "NEUTRAL_REQUESTED_DETAIL",
    "VERIFY_REFUSED_DETAIL",
    "claim_token",
    "issue_token",
    "reset_rate_limiters",
    "router",
]
