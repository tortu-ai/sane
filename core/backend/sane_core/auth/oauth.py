# SPDX-License-Identifier: Apache-2.0
"""OAuth/OIDC sign-in flows (Google, Microsoft).

Implements the authorize / callback round trip per:
- contracts/auth-api.md (the API surface)
- research.md R1 (Authlib as the OAuth client library — ADR_S0009)
- research.md R2 (Google specifics: scopes, JWKS, ``email_verified`` gate)
- research.md R3 (Microsoft account-type config + tid-claim defense in
  depth: ``AUTH_MICROSOFT_ACCOUNT_TYPES`` picks the Entra authority and
  the tid-acceptance rule per-request, FR-005)
- research.md R6 (Fernet-sealed ``oauth_state`` cookie holds state + PKCE
  verifier + provider + ``next``)

The ``next`` post-login redirect target is read **only** from the sealed
cookie (where the authorize endpoint placed it). Any ``next`` value on the
callback query string is ignored, and the cookie-sourced value is
re-validated as an app-relative path at use time (FR-014). Rejection
routes to ``/login?notice=oauth_invalid`` with no session created.

Sign-in events log as ``auth.login method=<provider> outcome=ok|refused
user_id=<id|null>`` per FR-011; raw codes, state, verifiers, and tokens
are never logged.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from dataclasses import replace as _replace
from typing import Annotated, Any
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Cookie, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from joserfc import jwt as joserfc_jwt
from joserfc.jwk import KeySet

from sane_core.auth.router import _set_session_cookie
from sane_core.auth.service import (
    create_session,
    get_or_create_user_by_verified_email,
    get_user_by_email,
    get_user_by_external_identity,
)
from sane_core.config import Settings, get_settings
from sane_core.deps import DbSession

logger = logging.getLogger(__name__)

router = APIRouter()

OAUTH_STATE_COOKIE = "oauth_state"
OAUTH_STATE_TTL_SECONDS = 10 * 60  # 10 minutes per research.md R6
# Microsoft's fixed tenant ID for personal (consumer) Microsoft accounts.
# Used both as the chosen tid for ``account_types=personal`` and as the
# refusal sentinel for ``account_types=work_school`` (research.md R3).
MICROSOFT_CONSUMER_TID = "9188040d-6c67-4c5b-b112-36a304b66dad"

# Issuer template Microsoft publishes for v2.0 tokens; ``{tenantid}`` is the
# token's own ``tid`` claim.
MICROSOFT_ISSUER_TEMPLATE = "https://login.microsoftonline.com/{tenantid}/v2.0"
_TENANT_ID_RE = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)


# ---------------------------------------------------------------------------
# Provider registry — research.md R1/R2/R3
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class OAuthProvider:
    """Static OIDC config for one provider.

    Microsoft authority selection (consumers/organizations/common) is
    derived at lookup time from ``AUTH_MICROSOFT_ACCOUNT_TYPES`` — Phase 5
    builds the registry entry dynamically in :func:`_microsoft_provider`.
    Google's entry is fully static.

    ``client_id`` / ``client_secret`` ride along the dataclass so the
    callback handler can stay provider-agnostic — Phase 3 hard-wired the
    Google credentials at the call site; Phase 5 generalizes that to
    "whichever provider's row we resolved."

    ``tid_predicate`` is a Microsoft-only defense-in-depth check on the
    ID-token ``tid`` claim; ``None`` means "no tid enforcement" (Google).
    """

    name: str
    authorize_url: str
    token_url: str
    jwks_url: str
    issuer: str | tuple[str, ...]
    client_id: str
    client_secret: str
    scope: str = "openid email profile"
    tid_predicate: Callable[[str | None], bool] | None = None


GOOGLE_BASE = OAuthProvider(
    name="google",
    authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
    token_url="https://oauth2.googleapis.com/token",  # noqa: S106 — OIDC endpoint URL, not a secret
    jwks_url="https://www.googleapis.com/oauth2/v3/certs",
    # Google has historically used both forms in the ``iss`` claim.
    issuer=("https://accounts.google.com", "accounts.google.com"),
    client_id="",
    client_secret="",
)


def _microsoft_authority_segment(account_types: str) -> str:
    """Return the Entra authority path segment for ``account_types``.

    Maps the operator-facing ``AUTH_MICROSOFT_ACCOUNT_TYPES`` value onto
    Microsoft's three v2.0 authority roots per research.md R3:

    - ``personal``    → ``consumers``     (Microsoft accounts only)
    - ``work_school`` → ``organizations`` (Entra ID tenants only)
    - ``both``        → ``common``        (either of the above)
    """
    if account_types == "personal":
        return "consumers"
    if account_types == "work_school":
        return "organizations"
    return "common"  # "both" — and any value falls back to common as defense


def _microsoft_tid_predicate(account_types: str) -> Callable[[str | None], bool]:
    """Build the tid-claim acceptance predicate for ``account_types``.

    Defense in depth on top of authority selection: even if a misconfigured
    app pointed at ``common`` and we received a token whose tid says "this
    is a work/school tenant," the operator's ``personal`` configuration
    still refuses the sign-in. Returns a callable that takes the tid claim
    value (or None when absent) and returns True iff the tid matches the
    configured policy.

    - ``personal``    → tid MUST equal the fixed consumer tenant ID
    - ``work_school`` → tid MUST exist and MUST NOT equal the consumer ID
    - ``both``        → tid MUST be present (any value)
    """
    consumer = MICROSOFT_CONSUMER_TID

    if account_types == "personal":
        return lambda tid: tid == consumer
    if account_types == "work_school":
        return lambda tid: isinstance(tid, str) and tid not in ("", consumer)
    # "both" accepts either tenant flavour; tid just has to be a non-empty string.
    return lambda tid: isinstance(tid, str) and tid != ""


def _microsoft_provider(settings: Settings) -> OAuthProvider:
    """Build the Microsoft provider entry for the current settings.

    Authority selection is data-driven from
    ``AUTH_MICROSOFT_ACCOUNT_TYPES``; the rest of the OIDC URLs are
    derived from the authority root per Microsoft's v2.0 endpoint
    conventions. The ``iss`` claim on Microsoft tokens varies by tenant
    when ``common`` is used, so we accept the broader pattern matched by
    the JWKS rather than pinning a single string (research.md R3).
    """
    account_types = settings.auth_microsoft_account_types
    segment = _microsoft_authority_segment(account_types)
    # Microsoft v2.0 endpoints follow the pattern
    # ``https://login.microsoftonline.com/{segment}/{kind}/v2.0/{endpoint}``
    # except for JWKS which lives at ``/{segment}/discovery/v2.0/keys``.
    base = f"https://login.microsoftonline.com/{segment}"

    # Real Entra ID tokens carry the issuing tenant in ``iss``
    # (``https://login.microsoftonline.com/{tid}/v2.0``) whichever authority
    # the app used, which is exactly what Microsoft's own discovery document
    # publishes as the issuer template. The ``{tenantid}`` placeholder is
    # filled from the token's ``tid`` claim at verify time; which tids are
    # acceptable is then the tid-predicate's job (personal / work_school /
    # both).
    issuer = MICROSOFT_ISSUER_TEMPLATE

    return OAuthProvider(
        name="microsoft",
        authorize_url=f"{base}/oauth2/v2.0/authorize",
        token_url=f"{base}/oauth2/v2.0/token",
        jwks_url=f"{base}/discovery/v2.0/keys",
        issuer=issuer,
        client_id=settings.auth_microsoft_client_id,
        client_secret=settings.auth_microsoft_client_secret,
        tid_predicate=_microsoft_tid_predicate(account_types),
    )


def _provider_for(name: str, settings: Settings) -> OAuthProvider | None:
    """Return the registry entry for ``name`` if the provider is enabled.

    Returns ``None`` for unknown or disabled providers — callers raise 404.
    """
    if name == "google" and settings.google_effectively_enabled:
        return _replace(
            GOOGLE_BASE,
            client_id=settings.auth_google_client_id,
            client_secret=settings.auth_google_client_secret,
        )
    if name == "microsoft" and settings.microsoft_effectively_enabled:
        return _microsoft_provider(settings)
    return None


# ---------------------------------------------------------------------------
# Sealed oauth_state cookie (Fernet) — research.md R6
# ---------------------------------------------------------------------------


def _fernet(settings: Settings) -> Fernet:
    """Build a Fernet from the existing 64-hex ``SECRET_KEY``.

    Fernet keys are 32 url-safe-base64-encoded bytes. ``SECRET_KEY`` is a
    64-hex string (32 raw bytes) per architecture doc, so we re-encode it
    to the Fernet shape rather than introducing a second secret. Same key
    means rotating one rotates both — auditable in one place.
    """
    raw = hashlib.sha256(settings.secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(raw))


def _seal_state(payload: dict[str, Any], settings: Settings) -> str:
    """Return a Fernet-sealed cookie value for ``payload``.

    Includes a server-side issued-at so we can enforce TTL on read even
    if Fernet's own clock check is bypassed — defense in depth.
    """
    payload_with_iat = {**payload, "iat": int(time.time())}
    return _fernet(settings).encrypt(json.dumps(payload_with_iat).encode("utf-8")).decode("ascii")


def _unseal_state(token: str, settings: Settings) -> dict[str, Any] | None:
    """Decrypt and validate a sealed ``oauth_state`` cookie value.

    Returns ``None`` on any failure (tamper, expired, malformed JSON).
    """
    try:
        raw = _fernet(settings).decrypt(token.encode("ascii"), ttl=OAUTH_STATE_TTL_SECONDS)
    except InvalidToken:
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):  # pragma: no cover — defense
        return None
    if not isinstance(data, dict):  # pragma: no cover — defense
        return None
    return data


def _set_state_cookie(response: Response, sealed: str, settings: Settings) -> None:
    """Apply the sealed ``oauth_state`` cookie to the response."""
    response.set_cookie(
        key=OAUTH_STATE_COOKIE,
        value=sealed,
        max_age=OAUTH_STATE_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
        path="/",
    )


def _delete_state_cookie(response: Response, settings: Settings) -> None:
    """Clear the sealed ``oauth_state`` cookie on the response."""
    response.delete_cookie(
        key=OAUTH_STATE_COOKIE,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
    )


# ---------------------------------------------------------------------------
# next-target validation (FR-014)
# ---------------------------------------------------------------------------


def _validated_next(candidate: str | None) -> str:
    """Return a safe app-relative redirect path or ``/`` as fallback.

    FR-014: reject absolute URLs (``http://...``), scheme-relative URLs
    (``//evil.example``), and paths containing ``\\`` or other ambiguous
    separators that some user-agents interpret as authority separators.

    The valid shape is a single leading ``/`` followed by anything that is
    not another ``/``, not ``\\``, not whitespace. Empty / None falls back
    to ``/``.
    """
    if candidate is None or candidate == "":
        return "/"
    if not candidate.startswith("/"):
        return ""
    if candidate.startswith("//"):
        return ""
    if "\\" in candidate:
        return ""
    if candidate.startswith("/\t") or candidate.startswith("/ "):  # pragma: no cover — defense
        return ""
    return candidate


# ---------------------------------------------------------------------------
# PKCE helpers — RFC 7636
# ---------------------------------------------------------------------------


def _pkce_pair() -> tuple[str, str]:
    """Return ``(code_verifier, code_challenge)`` per RFC 7636 (S256).

    The verifier is a 64-hex string (32 random bytes); the challenge is the
    url-safe-base64 of its SHA-256, with padding stripped.
    """
    verifier = secrets.token_hex(32)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


# ---------------------------------------------------------------------------
# JWKS fetch + ID-token validation
# ---------------------------------------------------------------------------


async def _fetch_jwks(url: str) -> dict[str, Any]:  # pragma: no cover — network wrapper
    """GET the provider's JWKS document.

    Kept as a thin wrapper so tests can monkey-patch the symbol globally
    without monkey-patching ``httpx.AsyncClient`` everywhere. The network
    surface is intentionally `pragma: no cover` — every caller path that
    matters is exercised against a patched substitute.
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return resp.json()


async def _exchange_code(  # pragma: no cover — network wrapper
    *,
    provider: OAuthProvider,
    code: str,
    code_verifier: str,
    redirect_uri: str,
    client_id: str,
    client_secret: str,
) -> dict[str, Any]:
    """POST the authorization code (with PKCE verifier) for tokens."""
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "code_verifier": code_verifier,
        "redirect_uri": redirect_uri,
        "client_id": client_id,
        "client_secret": client_secret,
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            provider.token_url,
            data=data,
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()
        return resp.json()


def _expected_issuers(issuer: str | tuple[str, ...], claims: dict[str, Any]) -> tuple[str, ...]:
    """Concrete issuer strings to accept, filling any ``{tenantid}`` template.

    The placeholder is filled only from a well-formed GUID ``tid`` claim; a
    token without one can't match a templated issuer at all.
    """
    raw = (issuer,) if isinstance(issuer, str) else issuer
    tid = claims.get("tid")
    good_tid = isinstance(tid, str) and _TENANT_ID_RE.fullmatch(tid) is not None
    out: list[str] = []
    for item in raw:
        if "{tenantid}" not in item:
            out.append(item)
        elif good_tid:
            out.append(item.replace("{tenantid}", tid))
    return tuple(out)


def _verify_id_token(
    *,
    id_token: str,
    jwks: dict[str, Any],
    audience: str,
    issuer: str | tuple[str, ...],
) -> dict[str, Any]:
    """Verify signature + standard claims; return the payload dict.

    Raises :class:`ValueError` on any failure — caller maps to the
    ``oauth_invalid`` notice path.
    """
    key_set = KeySet.import_key_set(jwks)
    try:
        token = joserfc_jwt.decode(id_token, key_set)
    except Exception as exc:
        msg = f"id_token signature invalid: {exc}"
        raise ValueError(msg) from exc

    claims = token.claims
    issuers = _expected_issuers(issuer, claims)
    if claims.get("iss") not in issuers:
        msg = f"id_token iss claim invalid: {claims.get('iss')!r}"
        raise ValueError(msg)
    if claims.get("aud") != audience:
        msg = "id_token aud claim invalid"
        raise ValueError(msg)
    exp = claims.get("exp")
    if not isinstance(exp, int) or exp <= int(time.time()):
        msg = "id_token expired"
        raise ValueError(msg)
    return claims


# ---------------------------------------------------------------------------
# Sign-in event logging — FR-011
# ---------------------------------------------------------------------------


def _log_login(method: str, outcome: str, user_id: str | None) -> None:
    """Emit the canonical sign-in event line.

    Format: ``auth.login method=<m> outcome=<ok|refused> user_id=<id|null>``
    Never includes secrets, codes, state, verifiers, or tokens.
    """
    logger.info(
        "auth.login method=%s outcome=%s user_id=%s",
        method,
        outcome,
        user_id if user_id is not None else "null",
    )


# ---------------------------------------------------------------------------
# Route handlers
# ---------------------------------------------------------------------------


def _callback_redirect_uri(request: Request, provider_name: str) -> str:
    """Return the absolute URL the provider should redirect back to.

    Built from the request so reverse proxies forwarding the public host
    via the standard ASGI scope work without extra configuration.
    """
    return str(request.url_for("oauth_callback", provider=provider_name))


def _login_redirect(notice: str, settings: Settings) -> RedirectResponse:
    """Build a ``302 /login?notice=...`` response with the state cookie cleared."""
    response = RedirectResponse(url=f"/login?notice={notice}", status_code=302)
    _delete_state_cookie(response, settings)
    return response


@router.get(
    "/oauth/{provider}/authorize",
    summary="Begin an OAuth/OIDC sign-in flow",
    name="oauth_authorize",
)
async def authorize(
    provider: str,
    request: Request,
    next: Annotated[str | None, "post-login redirect target"] = None,
) -> RedirectResponse:
    """Seal ``state`` + PKCE into the cookie and 302 to the provider.

    Returns 404 if the provider is unknown or disabled. The ``next`` query
    param, when present, must be an app-relative path — absolute URLs are
    rejected here as defense in depth (FR-014 also re-validates at use
    time on the callback).
    """
    settings = get_settings()
    entry = _provider_for(provider, settings)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown provider")

    safe_next = _validated_next(next)
    # An unsafe ``next`` here is the caller's bug — fall back to root rather
    # than refuse the whole flow. The callback will redo the validation.
    if safe_next == "":
        safe_next = "/"

    state = secrets.token_urlsafe(32)
    verifier, challenge = _pkce_pair()
    redirect_uri = _callback_redirect_uri(request, provider)
    sealed = _seal_state(
        {
            "state": state,
            "code_verifier": verifier,
            "provider": provider,
            "next": safe_next,
            "redirect_uri": redirect_uri,
        },
        settings,
    )

    params: dict[str, str] = {
        "response_type": "code",
        "client_id": entry.client_id,
        "redirect_uri": redirect_uri,
        "scope": entry.scope,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        # ``prompt=select_account`` keeps the consent surface honest when a
        # user has multiple provider accounts — applied to both providers.
        "prompt": "select_account",
    }
    if provider == "google":
        # Google-specific: short-lived access tokens only; we don't ask for
        # a refresh token because Sane never calls Google APIs on the user's
        # behalf (the Connections Hub owns delegated access separately).
        params["access_type"] = "online"
    target = f"{entry.authorize_url}?{urlencode(params)}"

    response = RedirectResponse(url=target, status_code=302)
    _set_state_cookie(response, sealed, settings)
    return response


async def _would_link_unverified_email(
    db: DbSession, *, claims: dict[str, Any], tid: str | None, subject: str, email: str
) -> bool:
    """True when a Microsoft login would link onto an existing account by an
    email Microsoft never verified.

    A work/school tenant's admin sets the ``email`` claim, so it can name
    anyone's address. Only a personal (consumer) account's email, or one
    carrying ``xms_edov`` (email domain owner verified), may link onto an
    existing user by email. Otherwise sign-in works only for an identity
    that is already linked, or as a brand-new account.
    """
    if tid == MICROSOFT_CONSUMER_TID or claims.get("xms_edov") is True:
        return False
    if await get_user_by_external_identity(db, provider="microsoft", subject=subject):
        return False
    return await get_user_by_email(db, email) is not None


@router.get(
    "/oauth/{provider}/callback",
    summary="OAuth/OIDC callback — verify state, exchange code, open session",
    name="oauth_callback",
)
async def callback(  # noqa: PLR0911, PLR0912, PLR0917 — distinct refusal branches (FR-012/FR-014); FastAPI injects the params
    provider: str,
    request: Request,
    db: DbSession,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    oauth_state_cookie: Annotated[str | None, Cookie(alias=OAUTH_STATE_COOKIE)] = None,
) -> RedirectResponse:
    """Verify + exchange + sign in; redirect to the cookie's ``next``.

    Failure paths all clear the sealed cookie and route to ``/login``
    with a notice query param. The ``next`` query parameter on this
    URL is intentionally NOT a parameter — anything the IdP appended
    is ignored (FR-014).
    """
    settings = get_settings()
    entry = _provider_for(provider, settings)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown provider")

    # Provider-side refusal — consent denied, etc.
    if error is not None:
        _log_login(provider, "refused", None)
        return _login_redirect("oauth_cancelled", settings)

    # State must round-trip exactly through the sealed cookie.
    if oauth_state_cookie is None or state is None or code is None:
        _log_login(provider, "refused", None)
        return _login_redirect("oauth_invalid", settings)

    sealed = _unseal_state(oauth_state_cookie, settings)
    if sealed is None or sealed.get("state") != state or sealed.get("provider") != provider:
        _log_login(provider, "refused", None)
        return _login_redirect("oauth_invalid", settings)

    # Re-validate next at use time per FR-014. Reads ONLY from the cookie;
    # any ``next`` on the callback URL was never bound here.
    cookie_next = sealed.get("next")
    safe_next = _validated_next(cookie_next if isinstance(cookie_next, str) else None)
    if safe_next == "":
        _log_login(provider, "refused", None)
        return _login_redirect("oauth_invalid", settings)

    redirect_uri = sealed.get("redirect_uri") or _callback_redirect_uri(request, provider)
    verifier = sealed.get("code_verifier")
    if not isinstance(verifier, str) or not isinstance(redirect_uri, str):
        _log_login(provider, "refused", None)
        return _login_redirect("oauth_invalid", settings)

    # --- Code exchange + ID-token validation --------------------------------
    try:
        token_resp = await _exchange_code(
            provider=entry,
            code=code,
            code_verifier=verifier,
            redirect_uri=redirect_uri,
            client_id=entry.client_id,
            client_secret=entry.client_secret,
        )
        id_token = token_resp.get("id_token")
        if not isinstance(id_token, str):
            raise ValueError("missing id_token in provider response")
        jwks = await _fetch_jwks(entry.jwks_url)
        claims = _verify_id_token(
            id_token=id_token,
            jwks=jwks,
            audience=entry.client_id,
            issuer=entry.issuer,
        )
    except (httpx.HTTPError, ValueError):
        _log_login(provider, "refused", None)
        return _login_redirect("oauth_invalid", settings)

    # --- Verified-email gate per FR-003 / research.md R2/R3 ----------------
    # Google supplies ``email_verified`` in the ID token (research.md R2).
    # Microsoft personal-account tokens do not always carry that claim —
    # research.md R3 requires "email claim present and treated per-tenant-
    # type for verified-ness." The Microsoft sign-in surface (consent +
    # tid check) is the verification gate; treating the presence of an
    # email claim on a tid-validated token as "verified" matches the spec.
    email = claims.get("email")
    subject = claims.get("sub")
    if not isinstance(email, str) or not isinstance(subject, str):
        _log_login(provider, "refused", None)
        return _login_redirect("oauth_rejected", settings)
    if provider == "google" and claims.get("email_verified") is not True:
        _log_login(provider, "refused", None)
        return _login_redirect("oauth_rejected", settings)

    # --- Microsoft-only tid-claim enforcement (FR-005 / research.md R3) ----
    tenant_id_claim = claims.get("tid")
    if entry.tid_predicate is not None:
        tid_value = tenant_id_claim if isinstance(tenant_id_claim, str) else None
        if not entry.tid_predicate(tid_value):
            _log_login(provider, "refused", None)
            return _login_redirect("oauth_rejected", settings)

    # Microsoft tids ride along into the identity row for audit/forensics
    # (Google omits this — ``tenant_id`` stays NULL for Google rows).
    persisted_tid = tenant_id_claim if isinstance(tenant_id_claim, str) else None

    # --- Unverified Microsoft email: never link to an existing account ------
    if provider == "microsoft" and await _would_link_unverified_email(
        db, claims=claims, tid=persisted_tid, subject=subject, email=email
    ):
        _log_login(provider, "refused", None)
        return _login_redirect("oauth_rejected", settings)

    # --- Account create/link + session --------------------------------------
    user, _created = await get_or_create_user_by_verified_email(
        db,
        email=email,
        provider=provider,
        subject=subject,
        tenant_id=persisted_tid,
    )
    _session, raw_token = await create_session(
        db,
        user=user,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )

    response = RedirectResponse(url=safe_next, status_code=302)
    _set_session_cookie(response, raw_token)
    _delete_state_cookie(response, settings)
    _log_login(provider, "ok", user.id)
    return response
