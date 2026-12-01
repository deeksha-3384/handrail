"""Authenticated encryption for Google OAuth credentials."""

import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from ..config import get_settings
from ..errors import HandrailError


def _cipher() -> Fernet:
    key = get_settings().token_encryption_key

    if not key:
        raise HandrailError(
            500,
            "configuration_error",
            "Token encryption is not configured",
        )

    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeError):
        raise HandrailError(
            500,
            "configuration_error",
            "Token encryption key is invalid",
        ) from None


def encrypt_token(payload: dict[str, Any]) -> str:
    """Encrypt credentials before writing them to the database."""
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return _cipher().encrypt(raw).decode("ascii")


def decrypt_token(encrypted: str) -> dict[str, Any]:
    """Authenticate and decrypt stored credentials."""
    try:
        raw = _cipher().decrypt(encrypted.encode("ascii"))
        payload = json.loads(raw.decode("utf-8"))

        if not isinstance(payload, dict):
            raise ValueError("Invalid token payload")

        return payload

    except (InvalidToken, ValueError, UnicodeError):
        raise HandrailError(
            500,
            "credential_error",
            "Stored credentials could not be decrypted",
        ) from None
