"""Fernet encryption for stored connection credentials, with key versions.

Keys come from config. ``CONNECTIONS_MASTER_KEY`` is key version 1;
``CONNECTIONS_KEYS`` adds more as ``'<version>:<key>'`` pairs. The highest
version is the *current* key and encrypts every new secret. Each stored secret
records the version that encrypted it (``connections.key_version``), so:

1. add a new key with a higher version to ``CONNECTIONS_KEYS`` and restart;
2. run ``python -m sane_core.cli connections rotate-keys`` to re-encrypt old
   secrets under it (:func:`sane_core.connections.service.rotate_connection_keys`);
3. once nothing uses an old version, remove that key from config.

This is MultiFernet's rotation, with the version written down so a secret is
always decrypted with the one key that made it. Losing a key that a stored
secret still uses makes that secret unrecoverable, so back keys up apart from
the database.

Helpers:

- :func:`encrypt` / :func:`encrypt_versioned` - plaintext to ciphertext
  (the latter also returns the key version used)
- :func:`decrypt` - ciphertext to plaintext; with ``key_version`` it uses only
  that key, without it any configured key
- :func:`reencrypt` - ciphertext under any version to ciphertext under the
  current one
- :func:`is_configured` / :func:`current_key_version`

Without any key (only allowed under ENV=test) encrypting or decrypting raises
:class:`MasterKeyMissingError`; it is never silent.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from sane_core.config import get_settings


class MasterKeyMissingError(RuntimeError):
    """Raised when encryption/decryption is attempted without a configured key."""


class CredentialTamperError(RuntimeError):
    """Raised when decryption fails — the ciphertext was modified or key rotated."""


class KeyVersionMissingError(CredentialTamperError):
    """The secret was encrypted with a key version that is no longer configured."""


@dataclass(frozen=True)
class _Keyring:
    ciphers: dict[int, Fernet]
    current: int

    def any_key(self) -> MultiFernet:
        return MultiFernet([self.ciphers[v] for v in sorted(self.ciphers, reverse=True)])


@lru_cache(maxsize=1)
def _keyring() -> _Keyring | None:
    """Return the cached keyring, or None if no key is configured."""
    keys = get_settings().connection_keys
    if not keys:
        return None
    # Settings already checked every key, so Fernet() can't fail here.
    ciphers = {version: Fernet(key.encode("utf-8")) for version, key in keys.items()}
    return _Keyring(ciphers=ciphers, current=max(ciphers))


def _require_keyring() -> _Keyring:
    keyring = _keyring()
    if keyring is None:
        msg = (
            "CONNECTIONS_MASTER_KEY is not configured. "
            "Generate one with: python -c "
            '"from cryptography.fernet import Fernet; '
            'print(Fernet.generate_key().decode())"'
        )
        raise MasterKeyMissingError(msg)
    return keyring


def is_configured() -> bool:
    """Return True if at least one key is configured."""
    return _keyring() is not None


def current_key_version() -> int:
    """The key version new secrets are encrypted with (the highest configured)."""
    return _require_keyring().current


def encrypt_versioned(plaintext: str) -> tuple[str, int]:
    """Encrypt with the current key; return ``(ciphertext, key_version)``."""
    keyring = _require_keyring()
    token = keyring.ciphers[keyring.current].encrypt(plaintext.encode("utf-8"))
    return token.decode("utf-8"), keyring.current


def encrypt(plaintext: str) -> str:
    """Encrypt a string (typically a JSON-serialized credential payload)."""
    return encrypt_versioned(plaintext)[0]


def decrypt(ciphertext: str, key_version: int | None = None) -> str:
    """Decrypt a string.

    With ``key_version``, only that key is tried (raises
    :class:`KeyVersionMissingError` if it isn't configured). Without it, every
    configured key is tried, newest first. Raises
    :class:`CredentialTamperError` when no key opens it.
    """
    keyring = _require_keyring()
    if key_version is None:
        cipher: Fernet | MultiFernet = keyring.any_key()
    else:
        found = keyring.ciphers.get(key_version)
        if found is None:
            msg = (
                f"Stored credential was encrypted with key version {key_version}, "
                "which is not configured. Add it back to CONNECTIONS_KEYS."
            )
            raise KeyVersionMissingError(msg)
        cipher = found
    try:
        return cipher.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        msg = (
            "Stored credential could not be decrypted. Either the ciphertext "
            "was tampered with or the master key has been rotated without "
            "re-encrypting existing records."
        )
        raise CredentialTamperError(msg) from exc


def reencrypt(ciphertext: str, key_version: int | None) -> tuple[str, int]:
    """Decrypt with ``key_version`` and encrypt again with the current key."""
    return encrypt_versioned(decrypt(ciphertext, key_version))


def reset_cache() -> None:
    """Clear the cached keyring. Tests call this after monkeypatching env."""
    _keyring.cache_clear()
