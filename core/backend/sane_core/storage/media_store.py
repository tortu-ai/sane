# SPDX-License-Identifier: Apache-2.0
"""Durable artifact / media blob storage port (promotion #534).

sane-core's :class:`sane_core.content.models.Media` row is a *reference* only
(``url`` / storage key); the bytes themselves live outside the DB and durable
storage was deferred (see that model's docstring: "actual upload handling +
storage lands in Phase 4+"). This module supplies the missing durable-storage
substrate as a swappable **Protocol** with three fulfilments, consolidating
three field-proven designs:

* **mytheon** ``MediaStorePort`` — the port shape (``put`` returns a
  ``storage_id``; ``get`` returns bytes) with a ``LocalDiskMediaStore``
  (blob + JSON sidecar per asset) for dev/CI and a structurally-conformant
  prod stub that raises until the real substrate is wired.
* **ORCA** durable artifacts — ``resolve()`` returns ``None`` (never raises)
  when a blob was deleted out-of-band, so an API layer maps it to a clean
  404/410 instead of a 500.
* **CareerForge** ``EncryptedFileTokenStore`` — the Fernet encrypted-at-rest
  variant, offered here as :class:`EncryptedFileMediaStore` for the
  secret-blob case.

Integration seam (intentionally NOT wired). A media upload endpoint would
``put()`` the uploaded bytes, persist the returned ``storage_id`` on
``Media.url`` (or a dedicated column), then ``get()`` / ``resolve()`` it on
read. This promotion is additive and opt-in: ``create_sane_app`` does not
construct a store. A consuming app builds one via
:func:`sane_core.storage.get_media_store` (settings-driven) or by constructing
a fulfilment directly. The default fulfilment is :class:`LocalDiskMediaStore`.
"""

from __future__ import annotations

import contextlib
import json
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

from cryptography.fernet import Fernet


class MediaStoreError(RuntimeError):
    """The media store is misconfigured or otherwise unusable."""


class ArtifactNotFoundError(FileNotFoundError):
    """``get()`` was asked for a ``storage_id`` that has no stored bytes.

    ``get`` raises this (bytes must exist to be returned). ``resolve`` never
    raises for the same missing-blob case — it returns ``None`` — so callers
    can turn an out-of-band deletion into a clean 404/410 rather than a 500
    (the ORCA durability semantic).
    """


@dataclass(frozen=True)
class StoredMedia:
    """Metadata for one stored blob — the sidecar record, minus the bytes.

    ``size_bytes`` is always the *plaintext* length, even for encrypted
    fulfilments, so it matches what ``get()`` hands back.
    """

    storage_id: str
    filename: str
    content_type: str
    size_bytes: int
    world_id: str | None = None


@runtime_checkable
class MediaStorePort(Protocol):
    """Swappable port for durable media/artifact blob storage.

    Contract:

    * ``put`` stores ``data`` and returns a fresh opaque ``storage_id``.
    * ``get`` returns the raw bytes for a ``storage_id`` or raises
      :class:`ArtifactNotFoundError`.
    * ``resolve`` returns :class:`StoredMedia` metadata, or ``None`` when the
      blob is absent (including out-of-band deletion). It MUST NEVER raise for
      a missing blob — that is what lets a caller emit a clean 404/410.
    * ``delete`` removes the blob (and any sidecar); returns ``True`` when a
      blob existed, ``False`` when there was nothing to delete (idempotent).
    """

    async def put(
        self,
        data: bytes,
        *,
        content_type: str,
        filename: str,
        world_id: str | None = None,
    ) -> str:
        """Store ``data``; return the new ``storage_id``."""
        ...

    async def get(self, storage_id: str) -> bytes:
        """Return the raw bytes for ``storage_id`` (raises if absent)."""
        ...

    async def resolve(self, storage_id: str) -> StoredMedia | None:
        """Return metadata for ``storage_id``, or ``None`` if absent (never raises)."""
        ...

    async def delete(self, storage_id: str) -> bool:
        """Delete the blob; return ``True`` if one existed (idempotent)."""
        ...


# ORCA vocabulary alias — identical contract, "artifact" naming.
ArtifactStorePort = MediaStorePort


def _new_storage_id() -> str:
    return uuid.uuid4().hex


_STORAGE_ID_RE = re.compile(r"[0-9a-f]{32}")


def _is_valid_storage_id(storage_id: object) -> bool:
    """True only for ids this store mints (``uuid4().hex``).

    Anything else (``../../etc/passwd``, an absolute path, a separator) never
    reaches the filesystem, so a caller passing a user-supplied id can't read
    or delete files outside the base directory.
    """
    return isinstance(storage_id, str) and _STORAGE_ID_RE.fullmatch(storage_id) is not None


class LocalDiskMediaStore:
    """Dev/CI default fulfilment: one blob file + one JSON sidecar per asset.

    Both live under a single configurable base directory. The blob is the
    source of truth for existence; the sidecar carries the :class:`StoredMedia`
    metadata. The base directory should be a persistent volume in any real
    deploy so blobs survive a process restart (same "persistent volume" deploy
    gap ORCA's durable-artifacts note names).
    """

    def __init__(self, base_dir: str | Path) -> None:
        self._base_dir = Path(base_dir)
        self._base_dir.mkdir(parents=True, exist_ok=True)

    def _paths(self, storage_id: str) -> tuple[Path, Path]:
        return self._base_dir / storage_id, self._base_dir / f"{storage_id}.json"

    async def put(
        self,
        data: bytes,
        *,
        content_type: str,
        filename: str,
        world_id: str | None = None,
    ) -> str:
        storage_id = _new_storage_id()
        blob_path, meta_path = self._paths(storage_id)
        blob_path.write_bytes(data)
        meta_path.write_text(
            json.dumps(
                {
                    "storage_id": storage_id,
                    "filename": filename,
                    "content_type": content_type,
                    "size_bytes": len(data),
                    "world_id": world_id,
                }
            )
        )
        return storage_id

    async def get(self, storage_id: str) -> bytes:
        if not _is_valid_storage_id(storage_id):
            raise ArtifactNotFoundError(f"No media blob for storage_id={storage_id!r}")
        blob_path, _ = self._paths(storage_id)
        if not blob_path.is_file():
            raise ArtifactNotFoundError(f"No media blob for storage_id={storage_id!r}")
        return blob_path.read_bytes()

    async def resolve(self, storage_id: str) -> StoredMedia | None:
        if not _is_valid_storage_id(storage_id):
            return None
        blob_path, meta_path = self._paths(storage_id)
        # The blob is the source of truth: if it was deleted out-of-band,
        # report absence (None) — never raise — so callers 404/410 cleanly.
        if not blob_path.is_file() or not meta_path.is_file():
            return None
        meta = json.loads(meta_path.read_text())
        return StoredMedia(
            storage_id=storage_id,
            filename=meta["filename"],
            content_type=meta["content_type"],
            size_bytes=meta["size_bytes"],
            world_id=meta.get("world_id"),
        )

    async def delete(self, storage_id: str) -> bool:
        if not _is_valid_storage_id(storage_id):
            return False
        blob_path, meta_path = self._paths(storage_id)
        existed = blob_path.is_file()
        blob_path.unlink(missing_ok=True)
        meta_path.unlink(missing_ok=True)
        return existed


class EncryptedFileMediaStore:
    """Encrypted-at-rest LocalDisk variant (CareerForge Fernet approach).

    Blob bytes are Fernet-encrypted (symmetric, authenticated) on disk; the
    JSON sidecar holds only *non-secret* metadata (filename, content type,
    plaintext size) so :meth:`resolve` stays cheap and never needs the key.
    :meth:`get` decrypts. Same Protocol, same ``None``-on-missing ``resolve``
    semantic — for the secret-blob case (e.g. private exports). The key is a
    urlsafe-base64 Fernet key, never derived from anything committed.
    """

    def __init__(self, base_dir: str | Path, key: str | bytes) -> None:
        self._base_dir = Path(base_dir)
        self._base_dir.mkdir(parents=True, exist_ok=True)
        self._key = key

    def _paths(self, storage_id: str) -> tuple[Path, Path]:
        return self._base_dir / f"{storage_id}.enc", self._base_dir / f"{storage_id}.json"

    def _fernet(self) -> Fernet:
        if not self._key:
            raise MediaStoreError(
                "No Fernet key configured for EncryptedFileMediaStore "
                "(set MEDIA_STORE_KEY or CONNECTIONS_MASTER_KEY)."
            )
        key = self._key.encode() if isinstance(self._key, str) else self._key
        return Fernet(key)

    async def put(
        self,
        data: bytes,
        *,
        content_type: str,
        filename: str,
        world_id: str | None = None,
    ) -> str:
        storage_id = _new_storage_id()
        blob_path, meta_path = self._paths(storage_id)
        blob_path.write_bytes(self._fernet().encrypt(data))
        meta_path.write_text(
            json.dumps(
                {
                    "storage_id": storage_id,
                    "filename": filename,
                    "content_type": content_type,
                    "size_bytes": len(data),
                    "world_id": world_id,
                }
            )
        )
        # Best-effort; not fatal on some filesystems / CI sandboxes.
        with contextlib.suppress(OSError):
            blob_path.chmod(0o600)
        return storage_id

    async def get(self, storage_id: str) -> bytes:
        if not _is_valid_storage_id(storage_id):
            raise ArtifactNotFoundError(f"No media blob for storage_id={storage_id!r}")
        blob_path, _ = self._paths(storage_id)
        if not blob_path.is_file():
            raise ArtifactNotFoundError(f"No media blob for storage_id={storage_id!r}")
        try:
            return self._fernet().decrypt(blob_path.read_bytes())
        except MediaStoreError:
            raise
        except Exception as exc:  # surfaced as a clean store error
            raise MediaStoreError(f"Could not decrypt media blob: {exc}") from exc

    async def resolve(self, storage_id: str) -> StoredMedia | None:
        if not _is_valid_storage_id(storage_id):
            return None
        blob_path, meta_path = self._paths(storage_id)
        if not blob_path.is_file() or not meta_path.is_file():
            return None
        meta = json.loads(meta_path.read_text())
        return StoredMedia(
            storage_id=storage_id,
            filename=meta["filename"],
            content_type=meta["content_type"],
            size_bytes=meta["size_bytes"],
            world_id=meta.get("world_id"),
        )

    async def delete(self, storage_id: str) -> bool:
        if not _is_valid_storage_id(storage_id):
            return False
        blob_path, meta_path = self._paths(storage_id)
        existed = blob_path.is_file()
        blob_path.unlink(missing_ok=True)
        meta_path.unlink(missing_ok=True)
        return existed


class SaneObjectStoreMediaStore:
    """Prod target fulfilment — Sane's object-storage bucket. Stubbed.

    Structurally satisfies :class:`MediaStorePort` so callers can be written
    against the port today, but every method raises ``NotImplementedError``
    until a real bucket client is wired in (same "throwaway stub boundary"
    posture mytheon used for its object-store fulfilment). Integration seam
    only — swap this in via ``MEDIA_STORE_BACKEND=object_store`` once the
    substrate lands; no caller changes.
    """

    _NOT_WIRED = "Sane object-storage substrate not yet wired (#534 prod fulfilment)."

    async def put(
        self,
        data: bytes,
        *,
        content_type: str,
        filename: str,
        world_id: str | None = None,
    ) -> str:
        raise NotImplementedError(self._NOT_WIRED)

    async def get(self, storage_id: str) -> bytes:
        raise NotImplementedError(self._NOT_WIRED)

    async def resolve(self, storage_id: str) -> StoredMedia | None:
        raise NotImplementedError(self._NOT_WIRED)

    async def delete(self, storage_id: str) -> bool:
        raise NotImplementedError(self._NOT_WIRED)
