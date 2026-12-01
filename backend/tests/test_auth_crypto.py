import pytest
from cryptography.fernet import Fernet

from backend.app.auth.crypto import encrypt_token, decrypt_token
from backend.app.config import get_settings
from backend.app.errors import HandrailError


@pytest.fixture
def encryption_key(monkeypatch):
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(
        get_settings(), "token_encryption_key", key
    )
    return key


def test_token_round_trip(encryption_key):
    payload = {
        "token": "fake-access-token",
        "refresh_token": "fake-refresh-token",
    }

    encrypted = encrypt_token(payload)

    assert "fake-access-token" not in encrypted
    assert "fake-refresh-token" not in encrypted
    assert decrypt_token(encrypted) == payload


def test_encryption_is_randomized(encryption_key):
    payload = {"token": "fake-token"}

    assert encrypt_token(payload) != encrypt_token(payload)


def test_tampered_token_rejected(encryption_key):
    encrypted = encrypt_token({"token": "fake-token"})

    with pytest.raises(HandrailError):
        decrypt_token("invalid-" + encrypted)


def test_wrong_key_rejected(encryption_key, monkeypatch):
    encrypted = encrypt_token({"token": "fake-token"})

    monkeypatch.setattr(
        get_settings(),
        "token_encryption_key",
        Fernet.generate_key().decode("ascii"),
    )

    with pytest.raises(HandrailError):
        decrypt_token(encrypted)


def test_missing_key_rejected(monkeypatch):
    monkeypatch.setattr(
        get_settings(), "token_encryption_key", ""
    )

    with pytest.raises(HandrailError):
        encrypt_token({"token": "fake-token"})


def test_invalid_key_rejected(monkeypatch):
    monkeypatch.setattr(
        get_settings(), "token_encryption_key", "invalid-key"
    )

    with pytest.raises(HandrailError):
        encrypt_token({"token": "fake-token"})
