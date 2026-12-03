# SPDX-License-Identifier: Apache-2.0
"""A user's own profile picture: ``/auth/me/picture``.

Mounted under ``/api/v1/auth`` beside ``/me``; every route needs a signed-in
user and touches only that user's picture.

| Route | Does |
|---|---|
| ``POST /me/picture`` | upload (multipart, one ``file`` part); answers the user |
| ``GET /me/picture`` | the picture, ``?size=small`` for the 128 px copy |
| ``DELETE /me/picture`` | remove it (204, also when there was none) |

A Sane admin sees and removes anyone's picture under
``/api/v1/admin/users/{id}/picture`` (:mod:`sane_core.admin.router`).

The upload is read with a hard cap (:data:`~sane_core.users.picture.MAX_UPLOAD_BYTES`
plus room for the multipart framing) before it is parsed, so an oversized
body is refused without being spooled to disk.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status
from starlette.datastructures import UploadFile
from starlette.types import Message

from sane_core.auth.deps import CurrentUser
from sane_core.auth.schemas import UserPublic
from sane_core.deps import DbSession
from sane_core.errors import NotFoundError
from sane_core.security.ratelimit import rate_limit
from sane_core.users.picture import (
    CONTENT_TYPE,
    MAX_UPLOAD_BYTES,
    PictureMissingError,
    PictureTooLargeError,
    Size,
    read_picture,
    remove_picture,
    set_picture,
)

router = APIRouter()

#: Room for the multipart boundary and part headers around the file.
_FRAMING_BYTES = 64 * 1024
_MAX_BODY = MAX_UPLOAD_BYTES + _FRAMING_BYTES

#: How long a browser keeps a picture whose URL carries the current ``v``.
_IMMUTABLE = "private, max-age=31536000, immutable"

_UPLOAD_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {
                        "file": {
                            "type": "string",
                            "format": "binary",
                            "description": (
                                "A JPEG, PNG, WebP, GIF, AVIF or HEIC picture, at most "
                                f"{MAX_UPLOAD_BYTES // (1024 * 1024)} MB."
                            ),
                        }
                    },
                }
            }
        },
    }
}


async def read_upload(request: Request) -> bytes:
    """The bytes of the request's one ``file`` part, read with a hard cap."""
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > _MAX_BODY:
        raise PictureTooLargeError
    received = 0

    async def capped_receive() -> Message:
        nonlocal received
        message = await request.receive()
        if message["type"] == "http.request":
            received += len(message.get("body", b""))
            if received > _MAX_BODY:
                raise PictureTooLargeError
        return message

    capped = Request(request.scope, capped_receive)
    async with capped.form(max_files=1, max_fields=0) as form:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise PictureMissingError
        data = await upload.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise PictureTooLargeError
    return data


def picture_response(request: Request, storage_id: str, data: bytes, *, current: bool) -> Response:
    """Serve a stored picture: WebP, no sniffing, cached by its ``v``.

    With ``current`` (the URL's ``v`` names this picture) the browser keeps
    it for a year: a new picture gets a new URL. Otherwise it revalidates
    with the ETag every time.
    """
    etag = f'"{storage_id}"'
    headers = {
        "ETag": etag,
        "Cache-Control": _IMMUTABLE if current else "private, no-cache",
        "Vary": "Cookie",
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": 'inline; filename="picture.webp"',
        "Cross-Origin-Resource-Policy": "same-origin",
    }
    if etag in {tag.strip() for tag in request.headers.get("if-none-match", "").split(",")}:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    return Response(content=data, media_type=CONTENT_TYPE, headers=headers)


@router.post(
    "/me/picture",
    response_model=UserPublic,
    summary="Upload your profile picture",
    dependencies=[Depends(rate_limit("account.picture"))],
    openapi_extra=_UPLOAD_BODY,
)
async def upload_my_picture(request: Request, user: CurrentUser, db: DbSession) -> UserPublic:
    """Set the caller's picture from a multipart upload (part ``file``).

    The bytes are decoded with Pillow, whatever their name or content type
    says; anything it can't read is a 422 ``picture_unreadable``. Over
    10 MB is a 413 ``picture_too_large``, over 50 megapixels a 422
    ``picture_too_many_pixels``. What is stored is a cleaned square WebP
    without any of the upload's metadata; the upload itself is not kept.
    """
    data = await read_upload(request)
    await set_picture(db, user, data)
    return UserPublic.model_validate(user)


@router.get(
    "/me/picture",
    summary="Your profile picture",
    response_class=Response,
    responses={200: {"content": {CONTENT_TYPE: {}}}, 404: {"description": "No picture"}},
)
async def get_my_picture(
    request: Request,
    user: CurrentUser,
    size: Size = "large",
    v: Annotated[str | None, Query(max_length=64)] = None,
) -> Response:
    """The caller's picture as WebP (512 px, or 128 px with ``size=small``); 404 without one."""
    found = await read_picture(user, size)
    if found is None:
        raise NotFoundError(key="sane.error.picture_not_found")
    storage_id, data = found
    current = v is not None and storage_id.startswith(v) and len(v) >= 8
    return picture_response(request, storage_id, data, current=current)


@router.delete(
    "/me/picture",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove your profile picture",
)
async def delete_my_picture(user: CurrentUser, db: DbSession) -> Response:
    """Remove the caller's picture and its files. 204 also when there was none."""
    await remove_picture(db, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


__all__ = ["picture_response", "read_upload", "router"]
