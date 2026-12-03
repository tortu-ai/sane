"""Unit tests for sane_core.connections.crypto."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from sane_core.config import get_settings
from sane_core.connections import crypto


@pytest.fixture(autouse=True)
def _ensure_master_key(monkeypatch: pytest.MonkeyPatch):
    """Set a valid master key for these tests. Reset cache on teardown."""
    key = Fernet.generate_key().decode()
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", key)
    get_settings.cache_clear()
    crypto.reset_cache()
    yield
    get_settings.cache_clear()
    crypto.reset_cache()


def test_is_configured_reports_true_when_key_set() -> None:
    assert crypto.is_configured() is True


def test_encrypt_decrypt_round_trip() -> None:
    plaintext = '{"api_key":"ghp_abc123","username":"ada"}'
    cipher = crypto.encrypt(plaintext)
    assert cipher != plaintext
    assert crypto.decrypt(cipher) == plaintext


def test_encrypt_produces_different_ciphertext_each_call() -> None:
    """Fernet includes a random IV — same plaintext encrypts to different ciphertext."""
    plaintext = "same-input"
    a = crypto.encrypt(plaintext)
    b = crypto.encrypt(plaintext)
    assert a != b
    assert crypto.decrypt(a) == crypto.decrypt(b) == plaintext


def test_decrypt_raises_on_tampered_ciphertext() -> None:
    cipher = crypto.encrypt("secret")
    # Change one character in the middle of the token (never to itself).
    swap = "Y" if cipher[10] == "X" else "X"
    tampered = cipher[:10] + swap + cipher[11:]
    with pytest.raises(crypto.CredentialTamperError):
        crypto.decrypt(tampered)


def test_decrypt_raises_on_key_rotation(monkeypatch: pytest.MonkeyPatch) -> None:
    """If the master key changes, old ciphertexts can't decrypt."""
    cipher = crypto.encrypt("secret")
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    crypto.reset_cache()
    with pytest.raises(crypto.CredentialTamperError):
        crypto.decrypt(cipher)


def test_encrypt_without_master_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", "")
    get_settings.cache_clear()
    crypto.reset_cache()
    assert crypto.is_configured() is False
    with pytest.raises(crypto.MasterKeyMissingError):
        crypto.encrypt("x")
    with pytest.raises(crypto.MasterKeyMissingError):
        crypto.decrypt("x")
