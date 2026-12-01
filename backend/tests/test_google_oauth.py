from types import SimpleNamespace
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlparse

import pytest

from backend.app.auth import google_oauth as oauth
from backend.app.auth.credentials import GOOGLE_SCOPES
from backend.app.config import get_settings
from backend.app.errors import HandrailError


@pytest.fixture
def oauth_config(monkeypatch):
    settings = get_settings()

    monkeypatch.setattr(
        settings, "google_client_id", "fake-client"
    )
    monkeypatch.setattr(
        settings, "google_client_secret", "fake-secret"
    )
    monkeypatch.setattr(
        settings,
        "google_redirect_uri",
        "http://localhost:8000/v1/auth/google/callback",
    )
    monkeypatch.setattr(
        settings,
        "sandbox_user_email",
        "sandbox@example.com",
    )

    return settings


def fake_credentials():
    return SimpleNamespace(
        token="fake-access-token",
        refresh_token="fake-refresh-token",
        granted_scopes=list(GOOGLE_SCOPES),
        scopes=list(GOOGLE_SCOPES),
    )


def test_authorization_url(oauth_config):
    url, state, verifier = oauth.begin_authorization()

    parsed = urlparse(url)
    params = parse_qs(parsed.query)

    assert parsed.scheme == "https"
    assert parsed.netloc == "accounts.google.com"
    assert params["state"] == [state]
    assert params["access_type"] == ["offline"]
    assert params["code_challenge_method"] == ["S256"]
    assert "code_challenge" in params
    assert len(verifier) >= 43
    assert set(params["scope"][0].split()) == set(GOOGLE_SCOPES)


def test_authorization_state_randomized(oauth_config):
    _, state_a, verifier_a = oauth.begin_authorization()
    _, state_b, verifier_b = oauth.begin_authorization()

    assert state_a != state_b
    assert verifier_a != verifier_b


def test_missing_oauth_configuration(
    oauth_config, monkeypatch
):
    monkeypatch.setattr(
        oauth_config, "google_client_secret", ""
    )

    with pytest.raises(HandrailError) as exc:
        oauth.begin_authorization()

    assert exc.value.status_code == 500


def test_valid_state():
    oauth.validate_state("matching-state", "matching-state")


@pytest.mark.parametrize(
    "expected,received",
    [
        ("expected", "wrong"),
        ("expected", ""),
        ("", "received"),
        ("expected", "invalid-state-\u00e9"),
    ],
)
def test_invalid_state(expected, received):
    with pytest.raises(HandrailError) as exc:
        oauth.validate_state(expected, received)

    assert exc.value.status_code == 400


def test_exchange_code(oauth_config, monkeypatch):
    flow = MagicMock()
    flow.credentials = fake_credentials()

    monkeypatch.setattr(
        oauth, "make_flow", lambda *args: flow
    )

    credentials = oauth.exchange_code(
        "fake-code", "state", "state", "verifier"
    )

    assert credentials.token == "fake-access-token"

    flow.fetch_token.assert_called_once_with(
        code="fake-code", timeout=20
    )


def test_state_mismatch_prevents_exchange(
    oauth_config, monkeypatch
):
    factory = MagicMock()

    monkeypatch.setattr(
        oauth, "make_flow", factory
    )

    with pytest.raises(HandrailError):
        oauth.exchange_code(
            "fake-code", "state-a", "state-b", "verifier"
        )

    factory.assert_not_called()


def test_exchange_failure_does_not_leak(
    oauth_config, monkeypatch
):
    flow = MagicMock()

    flow.fetch_token.side_effect = RuntimeError(
        "private-google-token-details"
    )

    monkeypatch.setattr(
        oauth, "make_flow", lambda *args: flow
    )

    with pytest.raises(HandrailError) as exc:
        oauth.exchange_code(
            "fake-code", "state", "state", "verifier"
        )

    assert exc.value.status_code == 502

    assert (
        "private-google-token-details"
        not in exc.value.message
    )


def test_missing_permissions_rejected(
    oauth_config, monkeypatch
):
    flow = MagicMock()

    credentials = fake_credentials()
    credentials.granted_scopes = [GOOGLE_SCOPES[0]]

    flow.credentials = credentials

    monkeypatch.setattr(
        oauth, "make_flow", lambda *args: flow
    )

    with pytest.raises(HandrailError) as exc:
        oauth.exchange_code(
            "fake-code", "state", "state", "verifier"
        )

    assert exc.value.status_code == 403


def mock_profile(monkeypatch, email):
    response = MagicMock()
    response.json.return_value = {
        "emailAddress": email
    }

    session = MagicMock()

    session.__enter__.return_value.get.return_value = response

    monkeypatch.setattr(
        "google.auth.transport.requests.AuthorizedSession",
        lambda credentials: session,
    )


def test_verified_sandbox_identity(
    oauth_config, monkeypatch
):
    mock_profile(monkeypatch, "Sandbox@Example.com")

    assert oauth.verify_sandbox_identity(
        fake_credentials()
    ) == "sandbox@example.com"


def test_other_google_account_blocked(
    oauth_config, monkeypatch
):
    mock_profile(monkeypatch, "personal@example.com")

    with pytest.raises(HandrailError) as exc:
        oauth.verify_sandbox_identity(
            fake_credentials()
        )

    assert exc.value.status_code == 403
