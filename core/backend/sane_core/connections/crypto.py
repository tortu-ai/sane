"""Fernet encryption wrapper for stored connection credentials.

The master key (``CONNECTIONS_MASTER_KEY`` env var) is a 32-byte
urlsafe-base64 value — generate once with
``Fernet.generate_key()``. Losing or rotating the key makes stored
credentials unrecoverable, so the operator must back it up independently
of the database.

This module exposes three helpers:

- :func:`encrypt` — plaintext str → ciphertext str (safe to store in DB)
- :func:`decrypt` — ciphertext str → plaintext str (raises on tamper)
- :func:`is_configured` — True if a valid master key is set; False otherwise

Dev and test environments may run without a master key (``is_configured()``
returns False). Attempting to call :func:`encrypt`/:func:`decrypt` without
a key raises :class:`MasterKeyMissingError` loudly — it is never silent.
"""

from __future__ import annotations

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from sane_core.config import get_settings


class MasterKeyMissingError(RuntimeError):
    """Raised when encryption/decryption is attempted without a configured key."""


class CredentialTamperError(RuntimeError):
    """Raised when decryption fails — the ciphertext was modified or key rotated."""


@lru_cache(maxsize=1)
def _fernet() -> Fernet | None:
    """Return the cached Fernet cipher, or None if no master key is configured."""
    key = get_settings().connections_master_key
    if not key:
        return None
    # Fernet raises ValueError on a malformed key; let it propagate — startup
    # should fail loudly if the key is wrong.
    return Fernet(key.encode("utf-8"))


def _require_fernet() -> Fernet:
    cipher = _fernet()
    if cipher is None:
        msg = (
            "CONNECTIONS_MASTER_KEY is not configured. "
            "Generate one with: python -c "
            '"from cryptography.fernet import Fernet; '
            'print(Fernet.generate_key().decode())"'
        )
        raise MasterKeyMissingError(msg)
    return cipher


def is_configured() -> bool:
    """Return True if the master key is present and well-formed."""
    return _fernet() is not None


def encrypt(plaintext: str) -> str:
    """Encrypt a string (typically a JSON-serialized credential payload)."""
    cipher = _require_fernet()
    return cipher.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt(ciphertext: str) -> str:
    """Decrypt a string. Raises :class:`CredentialTamperError` on tamper / rotation mismatch."""
    cipher = _require_fernet()
    try:
        return cipher.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        msg = (
            "Stored credential could not be decrypted. Either the ciphertext "
            "was tampered with or the master key has been rotated without "
            "re-encrypting existing records."
        )
        raise CredentialTamperError(msg) from exc


def reset_cache() -> None:
    """Clear the cached Fernet instance. Tests call this after monkeypatching env."""
    _fernet.cache_clear()
