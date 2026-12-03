# SPDX-License-Identifier: Apache-2.0
"""Shared OAuth machinery for the oauth-connect plugin, on Authlib.

Both sign-in (``oauth.py``) and, later, connecting outside accounts use
the same round trip:

1. ``new_flow`` makes a ``state`` and a PKCE verifier (Authlib's
   ``generate_token``), and ``authorization_url`` asks Authlib's
   ``AsyncOAuth2Client`` for the provider URL with the S256 challenge.
2. The state, verifier and post-flow target travel in a Fernet-sealed,
   httpOnly cookie with a 10-minute TTL (``seal_state`` /
   ``unseal_state``), so no server-side store is needed.
3. ``exchange_code`` trades the code (plus verifier) for tokens through
   Authlib's ``fetch_token``.

Redirect URIs are always built from configuration
(``Settings.public_base_url``), never from the request's Host header, so
the URI is exact and matches what the operator registered with the
provider. Post-flow targets must be app-relative paths (``validated_next``)
so a crafted link can't bounce a user to another site.
"""

from __future__ import annotations

import base64
import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any

from authlib.common.security import generate_token
from authlib.integrations.httpx_client import AsyncOAuth2Client
from authlib.oauth2.rfc6749.parameters import prepare_grant_uri
from authlib.oauth2.rfc7636 import create_s256_code_challenge
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Response

from sane_core.config import Settings

STATE_TTL_SECONDS = 10 * 60  # 10 minutes per research.md R6
HTTP_TIMEOUT_SECONDS = 10.0

# Test seam: an httpx transport for Authlib's client (None = the network).
# Authlib picks its own httpx flavour, so tests build the transport from
# the module Authlib uses.
_transport: Any = None


class TokenExchangeError(ValueError):
    """The provider refused the code, or the token endpoint couldn't be reached.

    A ``ValueError`` so the sign-in callback's single refusal branch keeps
    catching it. The message names the failure kind only, never a code,
    verifier or token.
    """


# ---------------------------------------------------------------------------
# Sealed state cookie (Fernet) — research.md R6
# ---------------------------------------------------------------------------


def _fernet(settings: Settings) -> Fernet:
    """Build a Fernet from the existing ``SECRET_KEY``.

    Fernet keys are 32 url-safe-base64-encoded bytes; we derive them from
    ``SECRET_KEY`` (SHA-256) rather than introducing a second secret, so
    rotating one rotates both.
    """
    raw = hashlib.sha256(settings.secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(raw))


def seal_state(payload: dict[str, Any], settings: Settings) -> str:
    """Return a Fernet-sealed cookie value for ``payload``.

    Includes a server-side issued-at so the TTL can be enforced on read
    even if Fernet's own clock check is bypassed — defense in depth.
    """
    payload_with_iat = {**payload, "iat": int(time.time())}
    return _fernet(settings).encrypt(json.dumps(payload_with_iat).encode("utf-8")).decode("ascii")


def unseal_state(token: str, settings: Settings) -> dict[str, Any] | None:
    """Decrypt and validate a sealed state cookie value.

    Returns ``None`` on any failure (tamper, expired, malformed JSON).
    """
    try:
        raw = _fernet(settings).decrypt(token.encode("ascii"), ttl=STATE_TTL_SECONDS)
    except InvalidToken:
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):  # pragma: no cover — defense
        return None
    if not isinstance(data, dict):  # pragma: no cover — defense
        return None
    return data


def set_state_cookie(response: Response, name: str, sealed: str, settings: Settings) -> None:
    """Apply a sealed state cookie to the response."""
    response.set_cookie(
        key=name,
        value=sealed,
        max_age=STATE_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
        path="/",
    )


def delete_state_cookie(response: Response, name: str, settings: Settings) -> None:
    """Clear a sealed state cookie on the response."""
    response.delete_cookie(
        key=name,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
    )


# ---------------------------------------------------------------------------
# next-target validation (FR-014)
# ---------------------------------------------------------------------------


def validated_next(candidate: str | None) -> str:
    """Return a safe app-relative redirect path, ``/`` for none, ``""`` if unsafe.

    FR-014: reject absolute URLs (``http://...``), scheme-relative URLs
    (``//evil.example``), and paths containing ``\\`` or a leading
    whitespace that some user-agents read as an authority separator.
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
# Redirect URIs — from configuration only
# ---------------------------------------------------------------------------


def redirect_uri(settings: Settings, path: str) -> str:
    """Return the exact redirect URI for ``path`` on the configured origin.

    ``path`` is the route's absolute path (``/api/v1/...``). The origin is
    ``APP_BASE_URL`` (or the first ``ALLOWED_ORIGINS`` entry); the request
    is never consulted, so a forged Host header can't move the redirect.
    """
    return f"{settings.public_base_url}{path}"


# ---------------------------------------------------------------------------
# Authorization request + code exchange (Authlib)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FlowStart:
    """The per-flow secrets: ``state`` for CSRF and the PKCE verifier."""

    state: str
    code_verifier: str


def new_flow() -> FlowStart:
    """Make a fresh state and a 64-character PKCE verifier (RFC 7636)."""
    return FlowStart(state=generate_token(43), code_verifier=generate_token(64))


def _client(*, client_id: str, client_secret: str, redirect: str) -> AsyncOAuth2Client:
    return AsyncOAuth2Client(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect,
        # Credentials in the form body, as both Google and Microsoft accept.
        token_endpoint_auth_method="client_secret_post",  # noqa: S106 — a method name, not a secret
        timeout=HTTP_TIMEOUT_SECONDS,
        transport=_transport,
    )


def authorization_url(
    *,
    endpoint: str,
    client_id: str,
    scope: str,
    redirect: str,
    flow: FlowStart,
    **extra: str,
) -> str:
    """Return the provider's authorization URL with state and the S256 challenge.

    Authlib composes the query (``response_type=code``, ``client_id``,
    ``redirect_uri``, ``scope``, ``state``, ``code_challenge``,
    ``code_challenge_method``); ``extra`` adds provider parameters such as
    ``prompt``.
    """
    return prepare_grant_uri(
        endpoint,
        client_id=client_id,
        response_type="code",
        redirect_uri=redirect,
        scope=scope,
        state=flow.state,
        code_challenge=create_s256_code_challenge(flow.code_verifier),
        code_challenge_method="S256",
        **extra,
    )


async def exchange_code(
    *,
    token_url: str,
    client_id: str,
    client_secret: str,
    code: str,
    code_verifier: str,
    redirect: str,
) -> dict[str, Any]:
    """Trade an authorization code (plus PKCE verifier) for the token response.

    Raises :class:`TokenExchangeError` on any failure: a provider error
    response, a malformed body, or a network error.
    """
    client = _client(client_id=client_id, client_secret=client_secret, redirect=redirect)
    try:
        async with client:
            token = await client.fetch_token(
                token_url,
                grant_type="authorization_code",
                code=code,
                code_verifier=code_verifier,
                redirect_uri=redirect,
            )
    except Exception as exc:
        # OAuthError (provider said no), a JSON decode error, or a transport
        # error from Authlib's httpx flavour. Only the type is kept.
        msg = f"token exchange failed: {type(exc).__name__}"
        raise TokenExchangeError(msg) from exc
    return dict(token)
