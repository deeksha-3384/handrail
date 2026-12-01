"""Handrail integration layer: real Google client and mock client."""
from __future__ import annotations

import os
from typing import Any, Callable

from .errors import EtagMismatch, IntegrationError, NotFoundError

__all__ = ["get_client", "is_mock_mode", "EtagMismatch", "IntegrationError", "NotFoundError"]

_mock_singleton = None


def is_mock_mode() -> bool:
    return os.getenv("MOCK_MODE", "true").strip().lower() in {"1", "true", "yes", "on"}


def get_client(creds_provider: Callable[[str], Any] | None = None):
    """MOCK_MODE=true -> shared in-memory mock. Otherwise the real client, which
    needs the backend's creds_provider(user_id). Tokens are never stored here."""
    global _mock_singleton
    if is_mock_mode():
        if _mock_singleton is None:
            from .mock_client import MockGoogleClient
            _mock_singleton = MockGoogleClient()
        return _mock_singleton
    if creds_provider is None:
        raise ValueError("creds_provider is required when MOCK_MODE is false")
    from .google_client import RealGoogleClient  # built in Phase 4
    return RealGoogleClient(creds_provider)