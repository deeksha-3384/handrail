from datetime import timedelta

import pytest
from cryptography.fernet import Fernet

from backend.app.auth.sessions import (
    store_oauth_attempt,
    consume_oauth_attempt,
    create_session,
    session_user,
    revoke_session,
    revoke_user_sessions,
    token_hash,
)
from backend.app.config import get_settings
from backend.app.db import models as m
from backend.app.db.models import utcnow
from backend.app.errors import HandrailError


@pytest.fixture
def session_db(db, monkeypatch):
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
    return db


def test_oauth_attempt_round_trip(session_db):
    db = session_db

    browser = store_oauth_attempt(
        db, "state-a", "verifier-a"
    )

    assert consume_oauth_attempt(
        db, "state-a", browser
    ) == "verifier-a"


def test_oauth_state_cannot_be_reused(session_db):
    db = session_db

    browser = store_oauth_attempt(
        db, "state-a", "verifier-a"
    )

    consume_oauth_attempt(db, "state-a", browser)

    with pytest.raises(HandrailError):
        consume_oauth_attempt(db, "state-a", browser)


def test_oauth_wrong_browser_rejected(session_db):
    db = session_db

    browser = store_oauth_attempt(
        db, "state-a", "verifier-a"
    )

    with pytest.raises(HandrailError):
        consume_oauth_attempt(
            db, "state-a", "wrong-browser"
        )

    assert consume_oauth_attempt(
        db, "state-a", browser
    ) == "verifier-a"


def test_expired_oauth_state_rejected(session_db):
    db = session_db

    browser = store_oauth_attempt(
        db, "state-a", "verifier-a"
    )

    row = db.get(
        m.OAuthAttempt, token_hash("state-a")
    )

    row.expires_at = utcnow() - timedelta(seconds=1)
    db.commit()

    with pytest.raises(HandrailError):
        consume_oauth_attempt(db, "state-a", browser)


def test_create_browser_session(session_db):
    db = session_db

    token = create_session(db, "user_a")

    assert session_user(db, token) == "user_a"
    assert db.get(m.BrowserSession, token) is None

    row = db.get(m.BrowserSession, token_hash(token))

    assert row.user_id == "user_a"


def test_invalid_session_rejected(session_db):
    with pytest.raises(HandrailError) as exc:
        session_user(session_db, "invalid-token")

    assert exc.value.status_code == 401


def test_missing_session_rejected(session_db):
    with pytest.raises(HandrailError) as exc:
        session_user(session_db, None)

    assert exc.value.status_code == 401


def test_expired_session_rejected(session_db):
    db = session_db

    token = create_session(db, "user_a")
    row = db.get(m.BrowserSession, token_hash(token))

    row.expires_at = utcnow() - timedelta(seconds=1)
    db.commit()

    with pytest.raises(HandrailError):
        session_user(db, token)


def test_session_revocation(session_db):
    db = session_db

    token = create_session(db, "user_a")
    revoke_session(db, token)

    with pytest.raises(HandrailError):
        session_user(db, token)


def test_revoke_user_sessions_isolated(session_db):
    db = session_db

    first = create_session(db, "user_a")
    second = create_session(db, "user_a")
    other = create_session(db, "user_b")

    revoke_user_sessions(db, "user_a")

    with pytest.raises(HandrailError):
        session_user(db, first)

    with pytest.raises(HandrailError):
        session_user(db, second)

    assert session_user(db, other) == "user_b"
