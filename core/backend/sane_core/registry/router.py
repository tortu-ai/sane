"""Registry router — /api/v1/registry/*."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import IntegrityError

from sane_core.auth.deps import CurrentUser
from sane_core.deps import DbSession
from sane_core.registry import service
from sane_core.registry.schemas import RegisteredAppPublic, RegistrationRequest

router = APIRouter()


@router.get(
    "",
    response_model=list[RegisteredAppPublic],
    summary="List my registered apps",
)
async def list_apps(user: CurrentUser, db: DbSession) -> list[RegisteredAppPublic]:
    rows = await service.list_apps(db, owner=user)
    return [RegisteredAppPublic.model_validate(r) for r in rows]


@router.post(
    "/register",
    response_model=RegisteredAppPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new Tier 1 / Tier 2 app by base URL",
)
async def register_app(
    payload: RegistrationRequest, user: CurrentUser, db: DbSession
) -> RegisteredAppPublic:
    """Fetch the remote manifest and store a normalized RegisteredApp record.

    Failure modes:
    - 400 on manifest fetch / validation failure (actionable error message)
    - 409 on duplicate base_url or manifest_id
    """
    try:
        app = await service.register_app(db, owner=user, base_url=str(payload.base_url))
    except service.ManifestFetchError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An app with this base URL or manifest id is already registered.",
        ) from exc

    return RegisteredAppPublic.model_validate(app)


@router.get(
    "/{app_id}",
    response_model=RegisteredAppPublic,
    summary="Get one registered app",
)
async def get_app(app_id: str, user: CurrentUser, db: DbSession) -> RegisteredAppPublic:
    app = await service.get_app(db, owner=user, app_id=app_id)
    if app is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Registered app not found"
        )
    return RegisteredAppPublic.model_validate(app)


@router.delete(
    "/{app_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a registered app",
)
async def remove_app(app_id: str, user: CurrentUser, db: DbSession) -> None:
    app = await service.get_app(db, owner=user, app_id=app_id)
    if app is None:
        # Idempotent — 204 whether or not it existed
        return
    await service.remove_app(db, owner=user, app=app)
