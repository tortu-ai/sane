# SPDX-License-Identifier: Apache-2.0
"""``sane_core.storage`` — durable media/artifact blob storage (promotion #534).

A swappable storage **Protocol** (:class:`MediaStorePort`, aliased
:data:`ArtifactStorePort`) with three fulfilments:

* :class:`LocalDiskMediaStore` — blob + JSON sidecar under a configurable data
  dir; the dev/CI default.
* :class:`EncryptedFileMediaStore` — the Fernet encrypted-at-rest variant.
* :class:`SaneObjectStoreMediaStore` — the prod target, stubbed (raises
  ``NotImplementedError`` until the real bucket client is wired).

``resolve()`` returns ``None`` (never raises) on a missing/out-of-band-deleted
blob so an API layer can emit a clean 404/410.

Opt-in and additive: nothing here is wired into ``create_sane_app``. Build a
store from settings with :func:`get_media_store`, or construct a fulfilment
directly. See :mod:`sane_core.storage.media_store` for the integration seam.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sane_core.config import get_settings
from sane_core.storage.media_store import (
    ArtifactNotFoundError,
    ArtifactStorePort,
    EncryptedFileMediaStore,
    LocalDiskMediaStore,
    MediaStoreError,
    MediaStorePort,
    SaneObjectStoreMediaStore,
    StoredMedia,
)

if TYPE_CHECKING:
    from sane_core.config import Settings


def get_media_store(settings: Settings | None = None) -> MediaStorePort:
    """Build the media store selected by settings (default LocalDisk).

    Reads ``MEDIA_STORE_BACKEND`` (``local_disk`` | ``encrypted_file`` |
    ``object_store``) and ``MEDIA_STORE_DIR``. The ``encrypted_file`` backend
    uses ``MEDIA_STORE_KEY``, falling back to ``CONNECTIONS_MASTER_KEY``.
    Constructing an ``object_store`` here is fine — it only raises when a
    method is actually called.
    """
    if settings is None:
        settings = get_settings()

    backend = settings.media_store_backend
    if backend == "local_disk":
        return LocalDiskMediaStore(settings.media_store_dir)
    if backend == "encrypted_file":
        key = settings.media_store_key or settings.connections_master_key
        return EncryptedFileMediaStore(settings.media_store_dir, key)
    if backend == "object_store":
        return SaneObjectStoreMediaStore()
    raise MediaStoreError(f"Unknown MEDIA_STORE_BACKEND: {backend!r}")


__all__ = [
    "ArtifactNotFoundError",
    "ArtifactStorePort",
    "EncryptedFileMediaStore",
    "LocalDiskMediaStore",
    "MediaStoreError",
    "MediaStorePort",
    "SaneObjectStoreMediaStore",
    "StoredMedia",
    "get_media_store",
]
