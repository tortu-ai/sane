# SPDX-License-Identifier: Apache-2.0
"""Profile pictures: decode, clean and store a user's optional picture.

A picture is optional. Without one, the screens show the user's initials.

Every upload goes through :func:`process_picture`, and only what it returns is
stored. The original bytes are never kept or served:

* The bytes are decoded with Pillow (and pillow-heif for HEIC, when the
  ``heic`` extra is installed, as it is in Sane's Docker image), whatever the
  file name or content type said.
  Only JPEG, PNG, WebP, GIF, AVIF and HEIC are tried, so no other decoder
  (and nothing that shells out, such as EPS) ever sees the bytes.
* The size is checked from the header before any pixel is decoded:
  :data:`MAX_UPLOAD_BYTES` and :data:`MAX_PIXELS`. This check is the
  decompression-bomb guard; it is explicit here instead of lowering
  Pillow's process-wide ``Image.MAX_IMAGE_PIXELS``, which apps share (and
  Pillow's own guard still stands behind it).
* The first frame of an animation is used, the EXIF orientation is applied,
  colours are converted to sRGB from an embedded ICC profile, and the
  picture is cropped to a centred square.
* Two sizes are written as WebP from fresh pixel buffers: :data:`LARGE_SIDE`
  and :data:`SMALL_SIDE` pixels square. Nothing from the upload's metadata
  (EXIF with GPS, XMP, ICC, comments) can come along.

The bytes live in the media store (:func:`sane_core.storage.get_media_store`);
``users.picture_id`` and ``users.picture_small_id`` hold its two storage ids.
An old picture's files are deleted once the change is committed, and a new
picture's files once its transaction rolls back, so a failed request leaves
nothing behind and a replaced picture leaves no orphan.
"""

from __future__ import annotations

import base64
import io
import logging
import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Literal

import anyio
from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session as SyncSession
from sqlalchemy.util import await_only

from sane_core.audit.service import record_audit
from sane_core.auth.models import User
from sane_core.errors import SaneError
from sane_core.storage import MediaStorePort, get_media_store

logger = logging.getLogger(__name__)

# The `heic` extra (pillow-heif): opt-in for a pip install, on in Sane's Docker
# image, where it is built from source, decode only. ADR_S0020 says why.
try:
    from pillow_heif import register_heif_opener
except ImportError:  # pragma: no cover - the dev environment installs it
    HEIC_SUPPORTED = False
else:
    register_heif_opener()
    HEIC_SUPPORTED = True

#: Largest upload accepted, in bytes (10 MB).
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
#: Most pixels a picture may have (50 megapixels: a 48 MP phone photo fits).
MAX_PIXELS = 50_000_000
#: Side of the stored picture, in pixels.
LARGE_SIDE = 512
#: Side of the small copy for lists and the sidebar, in pixels.
SMALL_SIDE = 128
#: WebP quality of both sizes.
WEBP_QUALITY = 82

CONTENT_TYPE = "image/webp"

#: The formats Pillow may try. HEIF exists only with the `heic` extra.
ACCEPTED_FORMATS: tuple[str, ...] = ("JPEG", "PNG", "WEBP", "GIF", "AVIF") + (
    ("HEIF",) if HEIC_SUPPORTED else ()
)

Size = Literal["large", "small"]


class PictureTooLargeError(SaneError):
    """The upload is over :data:`MAX_UPLOAD_BYTES`."""

    slug = "picture_too_large"
    status = 413

    def __init__(self) -> None:
        super().__init__(
            key="sane.error.picture_too_large", params={"mb": MAX_UPLOAD_BYTES // (1024 * 1024)}
        )


class PictureTooManyPixelsError(SaneError):
    """The picture is over :data:`MAX_PIXELS`."""

    slug = "picture_too_many_pixels"
    status = 422

    def __init__(self) -> None:
        super().__init__(
            key="sane.error.picture_too_many_pixels",
            params={"megapixels": MAX_PIXELS // 1_000_000},
        )


class PictureUnreadableError(SaneError):
    """Pillow can't read the upload as one of the accepted formats."""

    slug = "picture_unreadable"
    status = 422

    def __init__(self) -> None:
        super().__init__(key="sane.error.picture_unreadable")


class PictureMissingError(SaneError):
    """The upload has no ``file`` part."""

    slug = "picture_missing"
    status = 422

    def __init__(self) -> None:
        super().__init__(key="sane.error.picture_missing")


@dataclass(frozen=True)
class ProcessedPicture:
    """The two WebP files made from one upload."""

    large: bytes
    small: bytes


# ---------------------------------------------------------------------------
# Image processing (synchronous; run it in a worker thread)
# ---------------------------------------------------------------------------

_SRGB = ImageCms.createProfile("sRGB")


def _open(data: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data), formats=ACCEPTED_FORMATS)
    # Over Pillow's own limit is a warning (an error where warnings are
    # errors, as in the tests); the size check below refuses it either way.
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise PictureTooManyPixelsError from exc
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise PictureUnreadableError from exc
    width, height = image.size
    if width < 1 or height < 1:
        raise PictureUnreadableError
    if width * height > MAX_PIXELS:
        raise PictureTooManyPixelsError
    return image


def _decode(image: Image.Image) -> Image.Image:
    """The first frame, decoded, upright, in sRGB, as RGB or RGBA."""
    image.seek(0)
    # A JPEG can decode straight at 1/2, 1/4 or 1/8 scale; ask for no smaller
    # than the square we keep. Other formats ignore this.
    shorter = min(image.size)
    scale = LARGE_SIDE / shorter
    image.draft("RGB", (math.ceil(image.width * scale), math.ceil(image.height * scale)))
    image.load()
    upright = ImageOps.exif_transpose(image)
    has_alpha = upright.mode in {"RGBA", "LA", "PA", "RGBa", "La"} or (
        upright.mode == "P" and "transparency" in upright.info
    )
    mode = "RGBA" if has_alpha else "RGB"
    icc = image.info.get("icc_profile") or upright.info.get("icc_profile")
    if icc and upright.mode in {"RGB", "RGBA", "CMYK", "L"}:
        try:
            source = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            converted = ImageCms.profileToProfile(upright, source, _SRGB, outputMode=mode)
        except (ImageCms.PyCMSError, OSError, ValueError, TypeError):
            converted = None  # an unusable profile: keep the pixels as they are
        if converted is not None:
            return converted
    return upright.convert(mode)


def _square(image: Image.Image, side: int) -> Image.Image:
    shorter = min(image.size)
    left = (image.width - shorter) // 2
    top = (image.height - shorter) // 2
    box = (left, top, left + shorter, top + shorter)
    return image.resize((side, side), Image.Resampling.LANCZOS, box=box, reducing_gap=3.0)


def _webp(image: Image.Image) -> bytes:
    """Encode from a fresh buffer of the pixels alone, so no metadata can follow."""
    clean = Image.frombytes(image.mode, image.size, image.tobytes())
    out = io.BytesIO()
    clean.save(out, format="WEBP", quality=WEBP_QUALITY, method=4)
    return out.getvalue()


def process_picture(data: bytes) -> ProcessedPicture:
    """Turn an upload into the two clean WebP files Sane stores.

    Raises :class:`PictureTooLargeError`, :class:`PictureTooManyPixelsError`
    or :class:`PictureUnreadableError`; nothing is stored then.
    """
    if len(data) > MAX_UPLOAD_BYTES:
        raise PictureTooLargeError
    with _open(data) as image:
        try:
            pixels = _decode(image)
            large = _square(pixels, LARGE_SIDE)
        except (OSError, ValueError, SyntaxError, EOFError) as exc:
            raise PictureUnreadableError from exc  # a mode or file Pillow can't convert
    small = large.resize((SMALL_SIDE, SMALL_SIDE), Image.Resampling.LANCZOS)
    return ProcessedPicture(large=_webp(large), small=_webp(small))


# ---------------------------------------------------------------------------
# Deleting files when the transaction ends
# ---------------------------------------------------------------------------

_PENDING = "sane.users.picture_files"


def _delete_now(entries: Iterable[tuple[MediaStorePort, str]]) -> None:
    for store, storage_id in entries:
        try:
            await_only(store.delete(storage_id))
        except Exception:  # a file left behind must not fail the request
            logger.exception("Could not delete picture file %s", storage_id)


def _after_commit(session: SyncSession) -> None:
    pending = session.info.pop(_PENDING, None)
    if pending:
        _delete_now(pending["commit"])


def _after_rollback(session: SyncSession) -> None:
    pending = session.info.pop(_PENDING, None)
    if pending:
        _delete_now(pending["rollback"])


def delete_files_when_done(
    db: AsyncSession,
    store: MediaStorePort,
    *,
    on_commit: Iterable[str | None] = (),
    on_rollback: Iterable[str | None] = (),
) -> None:
    """Delete stored files once *db*'s transaction commits or rolls back.

    ``on_commit`` names files the committed rows no longer point at (an old
    picture); ``on_rollback`` names files only the rolled-back rows pointed
    at (a new picture). Deleting earlier would lose the old picture when the
    transaction fails, or leave the new one orphaned.
    """
    session = db.sync_session
    if not event.contains(session, "after_commit", _after_commit):
        event.listen(session, "after_commit", _after_commit)
        event.listen(session, "after_rollback", _after_rollback)
    pending = session.info.setdefault(_PENDING, {"commit": [], "rollback": []})
    pending["commit"].extend((store, i) for i in on_commit if i)
    pending["rollback"].extend((store, i) for i in on_rollback if i)


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------


def picture_store() -> MediaStorePort:
    """The media store pictures live in (``MEDIA_STORE_*`` settings)."""
    return get_media_store()


def picture_storage_id(user: User, size: Size = "large") -> str | None:
    """The storage id of *user*'s picture in *size*, or ``None`` without one."""
    return user.picture_id if size == "large" else user.picture_small_id


async def set_picture(
    db: AsyncSession,
    user: User,
    data: bytes,
    *,
    store: MediaStorePort | None = None,
    actor: User | None = None,
) -> User:
    """Make *data* *user*'s picture, replacing any they had.

    Decodes and cleans it (:func:`process_picture`, in a worker thread),
    stores both sizes and points the user at them. The old files go when the
    transaction commits. Records ``user.picture.update`` by *actor*
    (default: the user).
    """
    store = store or picture_store()
    processed = await anyio.to_thread.run_sync(process_picture, data)
    large_id = await store.put(processed.large, content_type=CONTENT_TYPE, filename="picture.webp")
    small_id = await store.put(
        processed.small, content_type=CONTENT_TYPE, filename="picture-small.webp"
    )
    old = (user.picture_id, user.picture_small_id)
    delete_files_when_done(db, store, on_commit=old, on_rollback=(large_id, small_id))
    user.picture_id = large_id
    user.picture_small_id = small_id
    await db.flush()
    await record_audit(
        db,
        action="user.picture.update",
        actor=actor or user,
        target_kind="user",
        target_id=user.id,
        details={"bytes": len(processed.large)},
    )
    return user


async def remove_picture(
    db: AsyncSession,
    user: User,
    *,
    store: MediaStorePort | None = None,
    actor: User | None = None,
    audit: bool = True,
) -> bool:
    """Remove *user*'s picture; ``False`` when they had none.

    The files go when the transaction commits. Records
    ``user.picture.remove`` by *actor* (default: the user) unless *audit*
    is off.
    """
    if user.picture_id is None and user.picture_small_id is None:
        return False
    store = store or picture_store()
    delete_files_when_done(db, store, on_commit=(user.picture_id, user.picture_small_id))
    user.picture_id = None
    user.picture_small_id = None
    await db.flush()
    if audit:
        await record_audit(
            db,
            action="user.picture.remove",
            actor=actor or user,
            target_kind="user",
            target_id=user.id,
        )
    return True


async def read_picture(
    user: User, size: Size = "large", *, store: MediaStorePort | None = None
) -> tuple[str, bytes] | None:
    """``(storage_id, bytes)`` of *user*'s picture, or ``None``.

    ``None`` too when the file has gone missing from the store, so the
    caller answers 404 rather than 500.
    """
    storage_id = picture_storage_id(user, size)
    if storage_id is None:
        return None
    store = store or picture_store()
    if await store.resolve(storage_id) is None:
        return None
    return storage_id, await store.get(storage_id)


# ---------------------------------------------------------------------------
# Export and "delete my data" (registered in sane_core.users.data)
# ---------------------------------------------------------------------------


async def export_picture(db: AsyncSession, user: User) -> list[dict[str, Any]]:
    """The user's picture as it is stored: the large WebP, base64-encoded."""
    found = await read_picture(user, "large")
    if found is None:
        return []
    _storage_id, data = found
    return [
        {
            "content_type": CONTENT_TYPE,
            "width": LARGE_SIDE,
            "height": LARGE_SIDE,
            "encoding": "base64",
            "data": base64.b64encode(data).decode("ascii"),
            "note": (
                f"The {SMALL_SIDE}px copy shown in lists is made from this one. "
                "The file you uploaded was never kept."
            ),
        }
    ]


async def erase_picture(db: AsyncSession, user: User) -> int:
    """Remove the user's picture and its files; 1 if there was one."""
    removed = await remove_picture(db, user, audit=False)
    return int(removed)
