from unittest.mock import MagicMock

import pytest
from fastapi import Request

from backend.app.api import routes
from backend.app.auth.sessions import (
    SESSION_COOKIE,
    create_session,
)
from backend.app.config import get_settings
from backend.app.db.models import User
from backend.app.errors import HandrailError
from integrations.google_client import RealGoogleClient
from integrations.mock_client import MockGoogleClient


def make_request(
    method="GET",
    token=None,
    origin=None,
):
    headers = []

    if token:
        headers.append((
            b"cookie",
            f"{SESSION_COOKIE}={token}".encode(),
        ))

    if origin:
        headers.append((
            b"origin",
            origin.encode(),
        ))

    return Request({
        "type": "http",
        "method": method,
        "path": "/v1/rails",
        "headers": headers,
        "query_string": b"",
    })


@pytest.fixture
def real_user(db, monkeypatch):
    monkeypatch.setattr(
        get_settings(), "mock_mode", False
    )

    monkeypatch.setattr(
        get_settings(),
        "allowed_origins",
        "http://localhost:3000",
    )

    db.add(User(
        id="usr_test",
        email="sandbox@example.com",
    ))

    db.commit()

    return create_session(db, "usr_test")


def test_mock_user_unchanged(db, monkeypatch):
    monkeypatch.setattr(
        get_settings(), "mock_mode", True
    )

    assert routes.current_user(
        make_request(), db
    ) == routes.DEMO_USER


def test_real_user_requires_session(db, real_user):
    with pytest.raises(HandrailError) as exc:
        routes.current_user(make_request(), db)

    assert exc.value.status_code == 401


def test_real_user_authenticated(db, real_user):
    request = make_request(token=real_user)

    assert routes.current_user(
        request, db
    ) == "usr_test"


def test_invalid_session_rejected(db, real_user):
    request = make_request(token="invalid")

    with pytest.raises(HandrailError) as exc:
        routes.current_user(request, db)

    assert exc.value.status_code == 401


def test_trusted_origin_write_allowed(db, real_user):
    request = make_request(
        method="POST",
        token=real_user,
        origin="http://localhost:3000",
    )

    assert routes.current_user(
        request, db
    ) == "usr_test"


def test_untrusted_origin_write_blocked(db, real_user):
    request = make_request(
        method="POST",
        token=real_user,
        origin="https://untrusted.example",
    )

    with pytest.raises(HandrailError) as exc:
        routes.current_user(request, db)

    assert exc.value.status_code == 403


def test_missing_origin_write_blocked(db, real_user):
    request = make_request(
        method="POST",
        token=real_user,
    )

    with pytest.raises(HandrailError) as exc:
        routes.current_user(request, db)

    assert exc.value.status_code == 403


def test_mock_client_unchanged(monkeypatch):
    monkeypatch.setattr(
        get_settings(), "mock_mode", True
    )

    monkeypatch.setenv("MOCK_MODE", "true")

    assert isinstance(
        routes.get_google_client(),
        MockGoogleClient,
    )


def test_real_client_uses_backend_provider(monkeypatch):
    monkeypatch.setattr(
        get_settings(), "mock_mode", False
    )

    provider = MagicMock()

    monkeypatch.setattr(
        routes, "credentials_provider", provider
    )

    client = routes.get_google_client()

    assert isinstance(client, RealGoogleClient)
    assert client._creds_provider is provider

    provider.assert_not_called()


def test_mock_mode_mismatch_rejected(monkeypatch):
    monkeypatch.setattr(
        get_settings(), "mock_mode", True
    )

    monkeypatch.setenv("MOCK_MODE", "false")

    with pytest.raises(HandrailError) as exc:
        routes.get_google_client()

    assert exc.value.status_code == 500
