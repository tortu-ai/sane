"""Registry service — manifest fetch + CRUD.

Fetches are made via an injected ``httpx.AsyncClient`` so tests can swap
in ``httpx.MockTransport`` without network I/O.
"""

from __future__ import annotations

import logging

import httpx
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.models import User
from sane_core.connections.tokens import revoke_tokens_for_app
from sane_core.net import UnsafeURLError, check_outbound_url
from sane_core.registry.models import AppStatus, RegisteredApp
from sane_core.registry.schemas import ManifestSchema

logger = logging.getLogger(__name__)

MANIFEST_PATH = "/.well-known/sane-manifest.json"
FETCH_TIMEOUT_SECONDS = 10.0


class ManifestFetchError(RuntimeError):
    """Raised when a remote manifest cannot be fetched or parsed."""


def _normalize_base_url(base_url: str) -> str:
    """Trim trailing slash from a base URL so joins are consistent."""
    return str(base_url).rstrip("/")


async def fetch_manifest(
    base_url: str, *, client: httpx.AsyncClient | None = None
) -> ManifestSchema:
    """GET {base_url}/.well-known/sane-manifest.json and validate the response.

    Creates a new async client if one isn't provided. Network failures and
    malformed responses both raise :class:`ManifestFetchError` — the router
    maps this to 400 Bad Request so operators see an actionable message.
    """
    url = _normalize_base_url(base_url) + MANIFEST_PATH
    try:
        await check_outbound_url(url)
    except UnsafeURLError as exc:
        raise ManifestFetchError(str(exc)) from exc

    owned_client = client is None
    if owned_client:
        client = httpx.AsyncClient(timeout=FETCH_TIMEOUT_SECONDS, follow_redirects=False)

    try:
        try:
            # Never follow redirects: a public host could bounce the request
            # to an internal address after the check above.
            response = await client.get(url, follow_redirects=False)
        except httpx.HTTPError as exc:
            msg = f"Could not reach {url}: {exc.__class__.__name__}"
            raise ManifestFetchError(msg) from exc

        if response.is_redirect:
            msg = "Manifest request was redirected; redirects are not followed."
            raise ManifestFetchError(msg)
        if response.status_code >= 400:
            msg = f"Manifest request returned HTTP {response.status_code}"
            raise ManifestFetchError(msg)

        try:
            payload = response.json()
        except ValueError as exc:  # JSONDecodeError subclass
            msg = "Manifest response was not valid JSON"
            raise ManifestFetchError(msg) from exc

        try:
            manifest = ManifestSchema.model_validate(payload)
        except ValidationError as exc:
            # Name the failing fields only; never echo the fetched body back.
            problems = "; ".join(
                f"{'.'.join(str(p) for p in err['loc']) or 'manifest'}: {err['msg']}"
                for err in exc.errors(include_url=False, include_input=False)
            )
            msg = f"Manifest failed validation: {problems}"
            raise ManifestFetchError(msg) from exc

        return manifest
    finally:
        if owned_client:
            await client.aclose()


async def list_apps(db: AsyncSession, *, owner: User) -> list[RegisteredApp]:
    """Return all apps registered by ``owner``, newest first."""
    stmt = (
        select(RegisteredApp)
        .where(RegisteredApp.owner_id == owner.id)
        .order_by(RegisteredApp.created_at.desc())
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_app(db: AsyncSession, *, owner: User, app_id: str) -> RegisteredApp | None:
    """Return one app by id, scoped to owner. None if missing or not owner's."""
    stmt = select(RegisteredApp).where(
        RegisteredApp.id == app_id, RegisteredApp.owner_id == owner.id
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def register_app(
    db: AsyncSession,
    *,
    owner: User,
    base_url: str,
    http_client: httpx.AsyncClient | None = None,
) -> RegisteredApp:
    """Fetch the manifest, validate, and persist a new RegisteredApp.

    Raises :class:`ManifestFetchError` on network / validation failures
    (router maps to 400). Raises :class:`IntegrityError` on duplicate
    base_url or manifest_id (router maps to 409).
    """
    manifest = await fetch_manifest(base_url, client=http_client)

    # Store the URL the user registered and was checked, never the base_url
    # the remote manifest claims (which could name an internal address).
    normalized_url = _normalize_base_url(str(base_url))
    app = RegisteredApp(
        owner_id=owner.id,
        manifest_id=manifest.id,
        name=manifest.name,
        base_url=normalized_url,
        app_type=manifest.type,
        manifest=manifest.model_dump(mode="json"),
        status=AppStatus.UNKNOWN,
    )
    db.add(app)
    await db.flush()
    logger.info(
        "registry.app_registered id=%s manifest_id=%s base_url=%s owner=%s",
        app.id,
        app.manifest_id,
        app.base_url,
        owner.id,
    )
    return app


async def remove_app(db: AsyncSession, *, owner: User, app: RegisteredApp) -> None:
    """Remove a registered app and revoke every delegated token issued to it."""
    logger.info(
        "registry.app_removed id=%s manifest_id=%s owner=%s",
        app.id,
        app.manifest_id,
        owner.id,
    )
    await revoke_tokens_for_app(db, app_id=app.id)
    await db.delete(app)
    await db.flush()
