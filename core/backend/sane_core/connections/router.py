"""Connections Hub router — /api/v1/connections/*."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import IntegrityError

from sane_core.auth.deps import CurrentUser
from sane_core.connections import crypto, service, tokens
from sane_core.connections.schemas import (
    ConnectionCreate,
    ConnectionPublic,
    ConnectionTestResult,
    ConnectionUpdate,
    DelegateRequest,
    DelegateResponse,
)
from sane_core.deps import DbSession
from sane_core.registry.models import RegisteredApp

router = APIRouter()


def _require_master_key_configured() -> None:
    """Return 503 if the Sane instance has no master key set.

    Prevents silent failures — if an operator tries to use the Connections
    Hub on a dev instance where they forgot to set CONNECTIONS_MASTER_KEY,
    they get an actionable error instead of cryptic crypto exceptions.
    """
    if not crypto.is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Connections Hub is not configured. Set CONNECTIONS_MASTER_KEY "
                "in the server environment — see docs/SECURITY.md."
            ),
        )


@router.get("", response_model=list[ConnectionPublic], summary="List my connections")
async def list_connections(user: CurrentUser, db: DbSession) -> list[ConnectionPublic]:
    rows = await service.list_connections(db, owner=user)
    return [ConnectionPublic.model_validate(r) for r in rows]


@router.post(
    "",
    response_model=ConnectionPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new connection",
)
async def create_connection(
    payload: ConnectionCreate, user: CurrentUser, db: DbSession
) -> ConnectionPublic:
    _require_master_key_configured()
    try:
        connection = await service.create_connection(db, owner=user, payload=payload)
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A connection with this name already exists for this provider.",
        ) from exc
    return ConnectionPublic.model_validate(connection)


@router.get(
    "/{connection_id}",
    response_model=ConnectionPublic,
    summary="Get one connection",
)
async def get_connection(connection_id: str, user: CurrentUser, db: DbSession) -> ConnectionPublic:
    connection = await service.get_connection(db, owner=user, connection_id=connection_id)
    if connection is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found")
    return ConnectionPublic.model_validate(connection)


@router.patch(
    "/{connection_id}",
    response_model=ConnectionPublic,
    summary="Update a connection",
)
async def update_connection(
    connection_id: str,
    payload: ConnectionUpdate,
    user: CurrentUser,
    db: DbSession,
) -> ConnectionPublic:
    _require_master_key_configured()
    connection = await service.get_connection(db, owner=user, connection_id=connection_id)
    if connection is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found")

    try:
        updated = await service.update_connection(
            db, owner=user, connection=connection, payload=payload
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return ConnectionPublic.model_validate(updated)


@router.delete(
    "/{connection_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a connection",
)
async def delete_connection(connection_id: str, user: CurrentUser, db: DbSession) -> None:
    connection = await service.get_connection(db, owner=user, connection_id=connection_id)
    if connection is None:
        # Idempotent — 204 whether it existed or not
        return
    await service.delete_connection(db, owner=user, connection=connection)


@router.post(
    "/{connection_id}/test",
    response_model=ConnectionTestResult,
    summary="Test that stored credentials still work",
)
async def test_connection(
    connection_id: str, user: CurrentUser, db: DbSession
) -> ConnectionTestResult:
    _require_master_key_configured()
    connection = await service.get_connection(db, owner=user, connection_id=connection_id)
    if connection is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found")
    return await service.test_connection(db, connection=connection)


@router.post(
    "/{connection_id}/delegate",
    response_model=DelegateResponse,
    summary="Issue a delegated token for a requesting app",
)
async def delegate(
    connection_id: str,
    payload: DelegateRequest,
    user: CurrentUser,
    db: DbSession,
) -> DelegateResponse:
    """Issue a time-limited delegated token for a requesting app.

    The response never carries the decrypted credentials: a browser session
    (or anything that steals one) must not be able to read third-party
    secrets out of Sane. A non-null ``requesting_app_id`` must be one of the
    caller's own registered apps, and the connection scope must allow it.
    Sane stores only the SHA-256 of the token; the raw value is returned once.
    """
    _require_master_key_configured()
    connection = await service.get_connection(db, owner=user, connection_id=connection_id)
    if connection is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found")

    if payload.requesting_app_id is not None:
        app = await db.get(RegisteredApp, payload.requesting_app_id)
        if app is None or app.owner_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="requesting_app_id is not one of your registered apps",
            )

    try:
        token_row, raw_token = await tokens.create_delegated_token(
            db,
            connection=connection,
            requesting_app_id=payload.requesting_app_id,
            expire_hours=payload.expire_hours,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    return DelegateResponse(
        token=raw_token,
        expires_at=token_row.expires_at,
        provider_type=connection.provider_type,
    )
