from datetime import datetime, timedelta
from urllib.parse import urlparse, parse_qs

import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient
from google.oauth2.credentials import Credentials

from backend.app.api import auth_routes
from backend.app.auth import google_oauth as oauth
from backend.app.auth.credentials import GOOGLE_SCOPES
from backend.app.auth.sessions import SESSION_COOKIE
from backend.app.config import get_settings
from backend.app.db import models as m
from backend.app.errors import HandrailError, error_response


@pytest.fixture
def auth_client(db, monkeypatch):
    settings = get_settings()

    values = {
        "mock_mode": False,
        "app_env": "local",
        "allowed_origins": "http://localhost:3000",
        "sandbox_user_email": "sandbox@example.com",
        "google_client_id": "fake-client",
        "google_client_secret": "fake-secret",
        "google_redirect_uri":
            "http://localhost:8000/v1/auth/google/callback",
        "token_encryption_key":
            Fernet.generate_key().decode("ascii"),
    }

    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)

    app = FastAPI()

    @app.exception_handler(HandrailError)
    async def handle_error(request, exc):
        return error_response(
            exc.status_code,
            exc.code,
            exc.message,
            exc.details,
        )

    app.include_router(
        auth_routes.router, prefix="/v1"
    )

    app.dependency_overrides[
        auth_routes.get_session
    ] = lambda: db

    with TestClient(
        app,
        base_url="http://localhost:8000",
    ) as client:
        yield client


def start(client):
    response = client.get(
        "/v1/auth/google/start",
        follow_redirects=False,
    )

    assert response.status_code == 303

    params = parse_qs(
        urlparse(response.headers["location"]).query
    )

    return params["state"][0]


def mock_google(monkeypatch):
    credentials = Credentials(
        token="fake-access-token",
        refresh_token="fake-refresh-token",
        scopes=list(GOOGLE_SCOPES),
        expiry=datetime.utcnow() + timedelta(hours=1),
    )

    monkeypatch.setattr(
        oauth,
        "exchange_code",
        lambda *args: credentials,
    )

    monkeypatch.setattr(
        oauth,
        "verify_sandbox_identity",
        lambda credentials: "sandbox@example.com",
    )


def test_google_start_sets_cookie(auth_client):
    state = start(auth_client)

    assert state
    assert auth_client.cookies.get("handrail_oauth")


def test_me_requires_session(auth_client):
    assert auth_client.get("/v1/me").status_code == 401


def test_invalid_callback_state(auth_client):
    start(auth_client)

    response = auth_client.get(
        "/v1/auth/google/callback",
        params={"code": "fake", "state": "wrong"},
    )

    assert response.status_code == 400


def test_callback_requires_browser(auth_client):
    state = start(auth_client)
    auth_client.cookies.clear()

    response = auth_client.get(
        "/v1/auth/google/callback",
        params={"code": "fake", "state": state},
    )

    assert response.status_code == 400


def test_successful_callback(
    auth_client, db, monkeypatch
):
    mock_google(monkeypatch)

    state = start(auth_client)

    response = auth_client.get(
        "/v1/auth/google/callback",
        params={"code": "fake", "state": state},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == (
        "http://localhost:3000/connect"
    )

    assert auth_client.cookies.get(SESSION_COOKIE)

    cookie = response.headers.get_list("set-cookie")

    assert any(
        SESSION_COOKIE in value
        and "httponly" in value.lower()
        for value in cookie
    )

    assert auth_client.cookies.get("handrail_oauth") is None

    result = auth_client.get("/v1/me")

    assert result.status_code == 200
    assert result.json()["email"] == "sandbox@example.com"
    assert result.json()["connected"] == {
        "gmail": True,
        "calendar": True,
    }

    row = db.query(m.Connection).one()

    assert "fake-access-token" not in row.encrypted_token


def test_callback_replay_rejected(
    auth_client, monkeypatch
):
    mock_google(monkeypatch)

    state = start(auth_client)
    browser = auth_client.cookies.get("handrail_oauth")

    params = {"code": "fake", "state": state}

    first = auth_client.get(
        "/v1/auth/google/callback",
        params=params,
        follow_redirects=False,
    )

    assert first.status_code == 303

    auth_client.cookies.set(
        "handrail_oauth",
        browser,
        domain="localhost.local",
        path="/v1/auth/google",
    )

    second = auth_client.get(
        "/v1/auth/google/callback",
        params=params,
        follow_redirects=False,
    )

    assert second.status_code == 400


def test_oauth_disabled_in_mock_mode(
    auth_client, monkeypatch
):
    monkeypatch.setattr(
        get_settings(), "mock_mode", True
    )

    assert auth_client.get(
        "/v1/auth/google/start"
    ).status_code == 404


def test_production_requires_https(
    auth_client, monkeypatch
):
    monkeypatch.setattr(
        get_settings(), "app_env", "production"
    )

    assert auth_client.get(
        "/v1/auth/google/start"
    ).status_code == 500
