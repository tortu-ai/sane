# SPDX-License-Identifier: Apache-2.0
"""Connecting outside accounts (OAuth) for the oauth-connect plugin.

A signed-in user connects an outside account (today: Google) so Sane apps
can call its API on their behalf. The round trip is the sign-in one, from
``flows``: state and a PKCE verifier from Authlib, sealed in an httpOnly
cookie, an exact redirect URI built from configuration, and the code
exchange through Authlib's client. The tokens land in the Connections
store through ``sane_core.connections.service``, encrypted like every
other credential.

Routes (mounted under ``/api/v1/auth``):

- ``GET /connect/providers`` — the providers this install can connect.
- ``GET /connect/{provider}/start`` — 302 to the provider's consent page.
- ``GET /connect/{provider}/callback`` — store the tokens, 302 back to the app.

The callback only stores tokens for the same signed-in user who started
the flow (the user id rides the sealed cookie), so a link from someone
else can't attach their account to yours. Where the user lands afterwards
is an app-relative path from the sealed cookie, never from the callback
URL, with ``connected=<provider>`` or ``connect_error=<reason>`` added.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from sane_core.auth.deps import CurrentUser
from sane_core.config import Settings, get_settings
from sane_core.connections import crypto
from sane_core.connections import service as connections_service
from sane_core.connections.models import ConnectionType
from sane_core.connections.schemas import (
    ConnectionCreate,
    ConnectionUpdate,
    CredentialPayload,
    GoogleOAuthCredential,
)
from sane_core.deps import DbSession
from sane_core.plugins.builtin.oauth_connect import flows
from sane_core.security.ratelimit import rate_limit

logger = logging.getLogger(__name__)

router = APIRouter()

CONNECT_STATE_COOKIE = "oauth_connect_state"
# Absolute path on the configured origin; the plugin mounts at /auth.
CONNECT_CALLBACK_PATH = "/api/v1/auth/connect/{provider}/callback"
DEFAULT_RETURN_PATH = "/connections"
DEFAULT_CONNECTION_NAME = {"google": "Google"}


# ---------------------------------------------------------------------------
# Provider settings
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ConnectProvider:
    """One outside-account provider: endpoints, client, scopes, and how its
    token response becomes a stored credential."""

    name: str
    connection_type: ConnectionType
    authorize_url: str
    token_url: str
    client_id: str
    client_secret: str
    scope: str
    extra_params: dict[str, str]
    to_credentials: Callable[[ConnectProvider, dict[str, Any]], CredentialPayload | None]


def _google_credentials(
    provider: ConnectProvider, token: dict[str, Any]
) -> CredentialPayload | None:
    """Google tokens as the Connections store's ``google-oauth`` credential.

    The store keeps the refresh token with the client that minted it; the
    short-lived access token is minted again from those when needed.
    """
    refresh_token = token.get("refresh_token")
    if not isinstance(refresh_token, str) or not refresh_token:
        return None
    return GoogleOAuthCredential(
        client_id=provider.client_id,
        client_secret=provider.client_secret,
        refresh_token=refresh_token,
    )


def connect_provider_for(name: str, settings: Settings) -> ConnectProvider | None:
    """Return the provider ``name`` if it is on and configured, else ``None``."""
    if name == "google" and settings.google_connect_effectively_enabled:
        return ConnectProvider(
            name="google",
            connection_type=ConnectionType.GOOGLE_OAUTH,
            authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
            token_url="https://oauth2.googleapis.com/token",  # noqa: S106 — endpoint URL, not a secret
            client_id=settings.google_connect_client_id,
            client_secret=settings.google_connect_client_secret,
            scope=settings.oauth_connect_google_scopes,
            # offline + consent: Google returns a refresh token every time.
            extra_params={
                "access_type": "offline",
                "prompt": "consent",
                "include_granted_scopes": "true",
            },
            to_credentials=_google_credentials,
        )
    return None


def enabled_connect_providers(settings: Settings) -> list[ConnectProvider]:
    """Every provider this install can connect, in a stable order."""
    found = (connect_provider_for(name, settings) for name in DEFAULT_CONNECTION_NAME)
    return [p for p in found if p is not None]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _callback_uri(settings: Settings, provider: str) -> str:
    return flows.redirect_uri(settings, CONNECT_CALLBACK_PATH.format(provider=provider))


def _back_to_app(target: str, settings: Settings, **params: str) -> RedirectResponse:
    """302 to an app-relative ``target`` with ``params`` added, state cookie cleared."""
    joiner = "&" if "?" in target else "?"
    response = RedirectResponse(url=f"{target}{joiner}{urlencode(params)}", status_code=302)
    flows.delete_state_cookie(response, CONNECT_STATE_COOKIE, settings)
    return response


def _log(provider: str, outcome: str, user_id: str, reason: str | None = None) -> None:
    """``oauth_connect.connect`` event. Never codes, state, verifiers or tokens."""
    logger.info(
        "oauth_connect.connect provider=%s outcome=%s user_id=%s reason=%s",
        provider,
        outcome,
        user_id,
        reason or "-",
    )


def _require_store() -> None:
    """503 when the Connections store can't encrypt (no master key)."""
    if not crypto.is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Connections Hub is not configured. Set CONNECTIONS_MASTER_KEY.",
        )


async def _exchange_code(
    *, provider: ConnectProvider, code: str, code_verifier: str, redirect_uri: str
) -> dict[str, Any]:
    """Trade the code for tokens through Authlib (test seam)."""
    return await flows.exchange_code(
        token_url=provider.token_url,
        client_id=provider.client_id,
        client_secret=provider.client_secret,
        code=code,
        code_verifier=code_verifier,
        redirect=redirect_uri,
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


class ConnectProviderPublic(BaseModel):
    """One connectable provider, as the app's settings page shows it."""

    id: str
    connection_type: str
    scopes: list[str]


@router.get(
    "/connect/providers",
    response_model=list[ConnectProviderPublic],
    summary="List the outside-account providers this install can connect",
)
async def connect_providers(_user: CurrentUser) -> list[ConnectProviderPublic]:
    settings = get_settings()
    return [
        ConnectProviderPublic(
            id=p.name, connection_type=p.connection_type.value, scopes=p.scope.split()
        )
        for p in enabled_connect_providers(settings)
    ]


@router.get(
    "/connect/{provider}/start",
    summary="Start connecting an outside account",
    dependencies=[Depends(rate_limit("oauth_connect"))],
    response_class=RedirectResponse,
    status_code=302,
)
async def connect_start(
    provider: str,
    user: CurrentUser,
    name: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
    next: Annotated[str | None, Query(max_length=2000)] = None,
) -> RedirectResponse:
    """Seal state + PKCE + who is connecting, and 302 to the provider.

    ``name`` labels the stored connection (default: the provider's name);
    connecting again under the same name replaces its tokens. ``next`` is
    where to land afterwards and must be an app-relative path.
    """
    settings = get_settings()
    entry = connect_provider_for(provider, settings)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown provider")
    _require_store()

    safe_next = flows.validated_next(next or DEFAULT_RETURN_PATH) or DEFAULT_RETURN_PATH
    label = (name or DEFAULT_CONNECTION_NAME[provider]).strip() or DEFAULT_CONNECTION_NAME[provider]
    flow = flows.new_flow()
    redirect = _callback_uri(settings, provider)
    sealed = flows.seal_state(
        {
            "state": flow.state,
            "code_verifier": flow.code_verifier,
            "provider": provider,
            "user_id": user.id,
            "name": label,
            "next": safe_next,
        },
        settings,
    )
    target = flows.authorization_url(
        endpoint=entry.authorize_url,
        client_id=entry.client_id,
        scope=entry.scope,
        redirect=redirect,
        flow=flow,
        **entry.extra_params,
    )
    response = RedirectResponse(url=target, status_code=302)
    flows.set_state_cookie(response, CONNECT_STATE_COOKIE, sealed, settings)
    return response


@router.get(
    "/connect/{provider}/callback",
    summary="Finish connecting an outside account",
    dependencies=[Depends(rate_limit("oauth_connect"))],
    response_class=RedirectResponse,
    status_code=302,
)
async def connect_callback(  # noqa: PLR0917 — FastAPI injects the params
    provider: str,
    user: CurrentUser,
    db: DbSession,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    state_cookie: Annotated[str | None, Cookie(alias=CONNECT_STATE_COOKIE)] = None,
) -> RedirectResponse:
    """Check state, exchange the code, store the tokens, 302 back to the app."""
    settings = get_settings()
    entry = connect_provider_for(provider, settings)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown provider")
    _require_store()

    sealed = flows.unseal_state(state_cookie, settings) if state_cookie else None
    if (
        sealed is None
        or state is None
        or sealed.get("state") != state
        or sealed.get("provider") != provider
        or sealed.get("user_id") != user.id
    ):
        _log(provider, "refused", user.id, "invalid_state")
        return _back_to_app(DEFAULT_RETURN_PATH, settings, connect_error="invalid")

    # Re-validated at use time; read only from the sealed cookie.
    target = flows.validated_next(sealed.get("next")) or DEFAULT_RETURN_PATH
    if error is not None:
        _log(provider, "refused", user.id, "cancelled")
        return _back_to_app(target, settings, connect_error="cancelled")
    verifier = sealed.get("code_verifier")
    label = sealed.get("name")
    if code is None or not isinstance(verifier, str) or not isinstance(label, str):
        _log(provider, "refused", user.id, "invalid_state")
        return _back_to_app(target, settings, connect_error="invalid")

    try:
        token = await _exchange_code(
            provider=entry,
            code=code,
            code_verifier=verifier,
            redirect_uri=_callback_uri(settings, provider),
        )
    except flows.TokenExchangeError:
        _log(provider, "refused", user.id, "exchange_failed")
        return _back_to_app(target, settings, connect_error="exchange_failed")

    credentials = entry.to_credentials(entry, token)
    if credentials is None:
        _log(provider, "refused", user.id, "no_refresh_token")
        return _back_to_app(target, settings, connect_error="no_refresh_token")

    # Connecting again under the same name replaces that connection's tokens.
    existing = next(
        (
            c
            for c in await connections_service.list_connections(db, owner=user)
            if c.provider_type == entry.connection_type and c.name == label
        ),
        None,
    )
    if existing is None:
        connection = await connections_service.create_connection(
            db,
            owner=user,
            payload=ConnectionCreate(name=label, credentials=credentials),
        )
    else:
        connection = await connections_service.update_connection(
            db,
            owner=user,
            connection=existing,
            payload=ConnectionUpdate(credentials=credentials),
        )
    _log(provider, "ok", user.id)
    return _back_to_app(target, settings, connected=provider, connection_id=connection.id)
