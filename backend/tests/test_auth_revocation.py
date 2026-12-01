from unittest.mock import MagicMock

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from backend.app.auth import revocation
from backend.app.auth.credentials import load_credentials
from backend.app.auth.crypto import encrypt_token
from backend.app.auth.sessions import (
    create_session,
    session_user,
)
from backend.app.config import get_settings
from backend.app.db import models as m
from backend.app.errors import HandrailError


@pytest.fixture
def connected_users(db, monkeypatch):
    monkeypatch.setattr(
        get_settings(),
        "token_encryption_key",
        Fernet.generate_key().decode("ascii"),
    )

    db.add_all([
        m.User(id="user_a", email="a@example.com"),
        m.User(id="user_b", email="b@example.com"),
    ])

    db.commit()

    for user_id in ("user_a", "user_b"):
        db.add(m.Connection(
            id="conn_" + user_id,
            user_id=user_id,
            app="google",
            scopes=[],
            encrypted_token=encrypt_token({
                "token": "access_" + user_id,
                "refresh_token": "refresh_" + user_id,
            }),
        ))

    db.commit()

    session_a = create_session(db, "user_a")
    session_b = create_session(db, "user_b")

    return db, session_a, session_b


def test_successful_disconnection(
    connected_users, monkeypatch
):
    db, session_a, _ = connected_users

    revoke = MagicMock(return_value=True)

    monkeypatch.setattr(
        revocation, "revoke_google_token", revoke
    )

    assert revocation.disconnect_google(
        db, "user_a"
    ) is True

    revoke.assert_called_once_with("refresh_user_a")

    row = db.get(m.Connection, "conn_user_a")

    assert row.revoked_at is not None
    assert row.encrypted_token is None

    with pytest.raises(HandrailError):
        session_user(db, session_a)


def test_disconnect_isolates_other_users(
    connected_users, monkeypatch
):
    db, _, session_b = connected_users

    monkeypatch.setattr(
        revocation,
        "revoke_google_token",
        lambda token: True,
    )

    revocation.disconnect_google(db, "user_a")

    other = db.get(m.Connection, "conn_user_b")

    assert other.revoked_at is None
    assert other.encrypted_token is not None
    assert session_user(db, session_b) == "user_b"


def test_remote_failure_still_disconnects_locally(
    connected_users, monkeypatch
):
    db, session_a, _ = connected_users

    monkeypatch.setattr(
        revocation,
        "revoke_google_token",
        lambda token: False,
    )

    assert revocation.disconnect_google(
        db, "user_a"
    ) is False

    row = db.get(m.Connection, "conn_user_a")

    assert row.revoked_at is not None
    assert row.encrypted_token is None

    with pytest.raises(HandrailError):
        session_user(db, session_a)


def test_disconnected_credentials_cannot_be_loaded(
    connected_users, monkeypatch
):
    db, _, _ = connected_users

    monkeypatch.setattr(
        revocation,
        "revoke_google_token",
        lambda token: True,
    )

    revocation.disconnect_google(db, "user_a")

    with pytest.raises(HandrailError) as exc:
        load_credentials(db, "user_a")

    assert exc.value.status_code == 401


def test_repeated_disconnection_is_safe(
    connected_users, monkeypatch
):
    db, _, _ = connected_users

    revoke = MagicMock(return_value=True)

    monkeypatch.setattr(
        revocation, "revoke_google_token", revoke
    )

    revocation.disconnect_google(db, "user_a")
    revocation.disconnect_google(db, "user_a")

    revoke.assert_called_once_with("refresh_user_a")


def test_unknown_user_rejected(
    connected_users,
):
    db, _, _ = connected_users

    with pytest.raises(HandrailError) as exc:
        revocation.disconnect_google(
            db, "unknown_user"
        )

    assert exc.value.status_code == 404
