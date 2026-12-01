from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from google.oauth2.credentials import Credentials

from backend.app.auth.credentials import (
    GOOGLE_SCOPES,
    active_connection,
    load_credentials,
    save_credentials,
)
from backend.app.auth.crypto import decrypt_token
from backend.app.config import get_settings
from backend.app.db.models import User, utcnow
from backend.app.errors import HandrailError


@pytest.fixture
def oauth_setup(db, monkeypatch):
    settings = get_settings()

    monkeypatch.setattr(
        settings,
        "token_encryption_key",
        Fernet.generate_key().decode("ascii"),
    )
    monkeypatch.setattr(
        settings, "google_client_id", "fake-client"
    )
    monkeypatch.setattr(
        settings, "google_client_secret", "fake-secret"
    )

    db.add_all([
        User(id="user_a", email="a@example.com"),
        User(id="user_b", email="b@example.com"),
    ])
    db.commit()

    return db


def fake_credentials(expired=False):
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    expiry = now + timedelta(
        hours=-1 if expired else 1
    )

    return Credentials(
        token="fake-access-token",
        refresh_token="fake-refresh-token",
        token_uri="https://oauth2.googleapis.com/token",
        client_id="fake-client",
        client_secret="fake-secret",
        scopes=list(GOOGLE_SCOPES),
        expiry=expiry,
    )


def test_credentials_saved_encrypted(oauth_setup):
    db = oauth_setup

    row = save_credentials(
        db, "user_a", fake_credentials()
    )

    assert row.user_id == "user_a"
    assert row.app == "google"
    assert row.revoked_at is None

    assert "fake-access-token" not in row.encrypted_token
    assert "fake-refresh-token" not in row.encrypted_token

    payload = decrypt_token(row.encrypted_token)

    assert payload["token"] == "fake-access-token"
    assert "client_secret" not in payload


def test_load_valid_credentials(oauth_setup):
    db = oauth_setup

    save_credentials(db, "user_a", fake_credentials())

    credentials = load_credentials(db, "user_a")

    assert credentials.token == "fake-access-token"
    assert credentials.refresh_token == "fake-refresh-token"
    assert credentials.valid


def test_credentials_user_isolation(oauth_setup):
    db = oauth_setup

    save_credentials(db, "user_a", fake_credentials())

    assert active_connection(db, "user_b") is None

    with pytest.raises(HandrailError) as exc:
        load_credentials(db, "user_b")

    assert exc.value.status_code == 401


def test_revoked_credentials_rejected(oauth_setup):
    db = oauth_setup

    row = save_credentials(
        db, "user_a", fake_credentials()
    )

    row.revoked_at = utcnow()
    db.commit()

    with pytest.raises(HandrailError) as exc:
        load_credentials(db, "user_a")

    assert exc.value.status_code == 401


def test_reconnect_replaces_old_credentials(oauth_setup):
    db = oauth_setup

    first = save_credentials(
        db, "user_a", fake_credentials()
    )

    second = save_credentials(
        db, "user_a", fake_credentials()
    )

    assert first.id != second.id
    assert first.revoked_at is not None
    assert first.encrypted_token is None
    assert active_connection(db, "user_a").id == second.id


def test_expired_credentials_refreshed(
    oauth_setup, monkeypatch
):
    db = oauth_setup

    row = save_credentials(
        db, "user_a", fake_credentials(expired=True)
    )

    original_ciphertext = row.encrypted_token

    def fake_refresh(self, request):
        self.token = "refreshed-access-token"
        self.expiry = (
            datetime.now(timezone.utc).replace(tzinfo=None)
            + timedelta(hours=1)
        )

    monkeypatch.setattr(
        Credentials, "refresh", fake_refresh
    )

    loaded = load_credentials(db, "user_a")

    assert loaded.token == "refreshed-access-token"
    assert row.encrypted_token != original_ciphertext

    payload = decrypt_token(row.encrypted_token)

    assert payload["token"] == "refreshed-access-token"


def test_refresh_failure_is_safe(oauth_setup, monkeypatch):
    db = oauth_setup

    save_credentials(
        db, "user_a", fake_credentials(expired=True)
    )

    def broken_refresh(self, request):
        raise RuntimeError("private-token-details")

    monkeypatch.setattr(
        Credentials, "refresh", broken_refresh
    )

    with pytest.raises(HandrailError) as exc:
        load_credentials(db, "user_a")

    assert exc.value.status_code == 502
    assert "private-token-details" not in exc.value.message


def test_incomplete_scopes_rejected(oauth_setup):
    db = oauth_setup

    credentials = Credentials(
        token="fake-access-token",
        refresh_token="fake-refresh-token",
        scopes=[GOOGLE_SCOPES[0]],
    )

    with pytest.raises(HandrailError) as exc:
        save_credentials(db, "user_a", credentials)

    assert exc.value.status_code == 403


def test_unknown_user_rejected(oauth_setup):
    db = oauth_setup

    with pytest.raises(HandrailError) as exc:
        save_credentials(
            db, "unknown_user", fake_credentials()
        )

    assert exc.value.status_code == 404
