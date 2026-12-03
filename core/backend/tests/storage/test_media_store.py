# SPDX-License-Identifier: Apache-2.0
"""Tests for ``sane_core.storage`` — the durable media-store port (#534).

Proves the promotion's four load-bearing guarantees:

1. ``put`` -> ``get`` round-trips a blob AND its metadata (``resolve``).
2. ``resolve`` returns ``None`` (never raises) after out-of-band deletion.
3. :class:`LocalDiskMediaStore` structurally satisfies :class:`MediaStorePort`.
4. The prod :class:`SaneObjectStoreMediaStore` stub conforms to the same port.

Plus the encrypted-at-rest variant and the settings-driven factory default.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from sane_core.config import get_settings
from sane_core.storage import (
    ArtifactNotFoundError,
    ArtifactStorePort,
    EncryptedFileMediaStore,
    LocalDiskMediaStore,
    MediaStorePort,
    SaneObjectStoreMediaStore,
    StoredMedia,
    get_media_store,
)

BLOB = b"\x89PNG\r\n\x1a\n hello sane media bytes"


# ---------------------------------------------------------------------------
# 1. put -> get round-trips blob + metadata
# ---------------------------------------------------------------------------
async def test_local_disk_put_get_round_trips_blob(tmp_path: Path) -> None:
    store = LocalDiskMediaStore(tmp_path)
    storage_id = await store.put(BLOB, content_type="image/png", filename="a.png")

    assert isinstance(storage_id, str) and storage_id
    assert await store.get(storage_id) == BLOB


async def test_local_disk_resolve_round_trips_metadata(tmp_path: Path) -> None:
    store = LocalDiskMediaStore(tmp_path)
    storage_id = await store.put(BLOB, content_type="image/png", filename="a.png", world_id="w1")

    ref = await store.resolve(storage_id)
    assert ref == StoredMedia(
        storage_id=storage_id,
        filename="a.png",
        content_type="image/png",
        size_bytes=len(BLOB),
        world_id="w1",
    )


async def test_local_disk_ids_are_unique(tmp_path: Path) -> None:
    store = LocalDiskMediaStore(tmp_path)
    a = await store.put(BLOB, content_type="text/plain", filename="a")
    b = await store.put(BLOB, content_type="text/plain", filename="b")
    assert a != b


# ---------------------------------------------------------------------------
# 2. resolve() returns None (not raising) after out-of-band deletion
# ---------------------------------------------------------------------------
async def test_resolve_returns_none_after_out_of_band_deletion(tmp_path: Path) -> None:
    store = LocalDiskMediaStore(tmp_path)
    storage_id = await store.put(BLOB, content_type="image/png", filename="a.png")

    # Someone nukes the blob outside the store (volume wipe, manual rm, ...).
    (tmp_path / storage_id).unlink()

    # resolve() must report absence, NOT raise — so the API returns 404/410.
    assert await store.resolve(storage_id) is None


async def test_resolve_returns_none_for_unknown_id(tmp_path: Path) -> None:
    store = LocalDiskMediaStore(tmp_path)
    assert await store.resolve("does-not-exist") is None


async def test_get_raises_on_missing_blob(tmp_path: Path) -> None:
    store = LocalDiskMediaStore(tmp_path)
    with pytest.raises(ArtifactNotFoundError):
        await store.get("nope")


async def test_delete_is_idempotent(tmp_path: Path) -> None:
    store = LocalDiskMediaStore(tmp_path)
    storage_id = await store.put(BLOB, content_type="image/png", filename="a.png")

    assert await store.delete(storage_id) is True
    assert await store.resolve(storage_id) is None
    # Second delete is a no-op, still no raise.
    assert await store.delete(storage_id) is False


# ---------------------------------------------------------------------------
# 3. Protocol is satisfied by LocalDisk (structural / runtime-checkable)
# ---------------------------------------------------------------------------
def test_local_disk_satisfies_port(tmp_path: Path) -> None:
    store = LocalDiskMediaStore(tmp_path)
    assert isinstance(store, MediaStorePort)
    # ArtifactStorePort is the ORCA-vocabulary alias of the same Protocol.
    assert isinstance(store, ArtifactStorePort)


def test_encrypted_store_satisfies_port(tmp_path: Path) -> None:
    store = EncryptedFileMediaStore(tmp_path, Fernet.generate_key())
    assert isinstance(store, MediaStorePort)


# ---------------------------------------------------------------------------
# 4. The prod stub conforms to the same interface
# ---------------------------------------------------------------------------
def test_object_store_stub_satisfies_port() -> None:
    assert isinstance(SaneObjectStoreMediaStore(), MediaStorePort)


async def test_object_store_stub_methods_raise_not_implemented() -> None:
    store = SaneObjectStoreMediaStore()
    with pytest.raises(NotImplementedError):
        await store.put(BLOB, content_type="image/png", filename="a.png")
    with pytest.raises(NotImplementedError):
        await store.get("x")
    with pytest.raises(NotImplementedError):
        await store.resolve("x")
    with pytest.raises(NotImplementedError):
        await store.delete("x")


# ---------------------------------------------------------------------------
# EncryptedFile variant — round-trips AND is encrypted at rest
# ---------------------------------------------------------------------------
async def test_encrypted_store_round_trips_and_is_encrypted_at_rest(tmp_path: Path) -> None:
    store = EncryptedFileMediaStore(tmp_path, Fernet.generate_key())
    storage_id = await store.put(BLOB, content_type="image/png", filename="a.png")

    # Round-trips through decryption.
    assert await store.get(storage_id) == BLOB

    # On-disk blob is ciphertext, not the plaintext bytes.
    on_disk = (tmp_path / f"{storage_id}.enc").read_bytes()
    assert on_disk != BLOB
    assert BLOB not in on_disk

    # Same durability contract: resolve is None after out-of-band deletion.
    (tmp_path / f"{storage_id}.enc").unlink()
    assert await store.resolve(storage_id) is None


async def test_encrypted_store_reports_plaintext_size(tmp_path: Path) -> None:
    store = EncryptedFileMediaStore(tmp_path, Fernet.generate_key())
    storage_id = await store.put(BLOB, content_type="image/png", filename="a.png")
    ref = await store.resolve(storage_id)
    assert ref is not None
    assert ref.size_bytes == len(BLOB)


# ---------------------------------------------------------------------------
# Settings-driven factory — LocalDisk is the default
# ---------------------------------------------------------------------------
def test_factory_defaults_to_local_disk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEDIA_STORE_DIR", str(tmp_path / "media"))
    get_settings.cache_clear()
    store = get_media_store(get_settings())
    assert isinstance(store, LocalDiskMediaStore)


def test_factory_object_store_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEDIA_STORE_BACKEND", "object_store")
    get_settings.cache_clear()
    store = get_media_store(get_settings())
    assert isinstance(store, SaneObjectStoreMediaStore)


# ---------------------------------------------------------------------------
# H8: a storage id never becomes a path outside the base directory
# ---------------------------------------------------------------------------

_BAD_IDS = ["../outside", "../../etc/passwd", "/etc/passwd", "a/b", "", "A" * 32]


def _stores(base: Path):
    return [LocalDiskMediaStore(base), EncryptedFileMediaStore(base, Fernet.generate_key())]


@pytest.mark.asvs("V5.3.2")
@pytest.mark.parametrize("bad_id", _BAD_IDS)
async def test_bad_storage_ids_never_touch_the_filesystem(tmp_path: Path, bad_id: str) -> None:
    base = tmp_path / "media"
    victim = tmp_path / "outside"
    victim.write_bytes(b"secret")
    (tmp_path / "outside.json").write_text("{}")
    (tmp_path / "outside.enc").write_bytes(b"x")
    for store in _stores(base):
        with pytest.raises(ArtifactNotFoundError):
            await store.get(bad_id)
        assert await store.resolve(bad_id) is None
        assert await store.delete(bad_id) is False
    assert victim.read_bytes() == b"secret"
    assert (tmp_path / "outside.json").exists()
    assert (tmp_path / "outside.enc").exists()
