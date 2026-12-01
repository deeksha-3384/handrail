"""Opaque browser sessions and single-use OAuth state."""

import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from ..db import models as m
from ..db.models import utcnow
from ..errors import HandrailError
from .crypto import encrypt_token, decrypt_token


OAUTH_COOKIE = "handrail_oauth"
SESSION_COOKIE = "handrail_session"

OAUTH_TTL_SECONDS = 600
SESSION_TTL_SECONDS = 28800


def token_hash(value: str) -> str:
    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def store_oauth_attempt(
    db: Session,
    state: str,
    verifier: str,
) -> str:
    browser_token = new_token()
    now = utcnow()

    db.execute(
        delete(m.OAuthAttempt).where(
            m.OAuthAttempt.expires_at <= now
        )
    )

    row = m.OAuthAttempt(
        state_hash=token_hash(state),
        browser_hash=token_hash(browser_token),
        encrypted_verifier=encrypt_token({
            "verifier": verifier
        }),
        expires_at=now + timedelta(
            seconds=OAUTH_TTL_SECONDS
        ),
    )

    db.add(row)
    db.commit()

    return browser_token


def consume_oauth_attempt(
    db: Session,
    state: str,
    browser_token: str,
) -> str:
    if not state or not browser_token:
        raise HandrailError(
            400,
            "invalid_request",
            "Invalid or expired OAuth session",
        )

    result = db.execute(
        delete(m.OAuthAttempt)
        .where(
            m.OAuthAttempt.state_hash == token_hash(state),
            m.OAuthAttempt.browser_hash == token_hash(
                browser_token
            ),
            m.OAuthAttempt.expires_at > utcnow(),
        )
        .returning(m.OAuthAttempt.encrypted_verifier)
    ).scalar_one_or_none()

    db.commit()

    if result is None:
        raise HandrailError(
            400,
            "invalid_request",
            "Invalid or expired OAuth session",
        )

    return decrypt_token(result)["verifier"]


def create_session(
    db: Session,
    user_id: str,
) -> str:
    if db.get(m.User, user_id) is None:
        raise HandrailError(
            404, "not_found", "User not found"
        )

    token = new_token()
    now = utcnow()

    db.execute(
        delete(m.BrowserSession).where(
            m.BrowserSession.expires_at <= now
        )
    )

    db.add(m.BrowserSession(
        token_hash=token_hash(token),
        user_id=user_id,
        expires_at=now + timedelta(
            seconds=SESSION_TTL_SECONDS
        ),
    ))

    db.commit()

    return token


def session_user(
    db: Session,
    token: str | None,
) -> str:
    if not token:
        raise HandrailError(
            401, "unauthorized", "Sign-in required"
        )

    row = db.get(
        m.BrowserSession,
        token_hash(token),
    )

    if row is None or row.expires_at <= utcnow():
        raise HandrailError(
            401,
            "unauthorized",
            "Session is invalid or expired",
        )

    if db.get(m.User, row.user_id) is None:
        raise HandrailError(
            401, "unauthorized", "User not found"
        )

    return row.user_id


def revoke_session(
    db: Session,
    token: str | None,
) -> None:
    if token:
        db.execute(
            delete(m.BrowserSession).where(
                m.BrowserSession.token_hash
                == token_hash(token)
            )
        )

        db.commit()


def revoke_user_sessions(
    db: Session,
    user_id: str,
) -> None:
    db.execute(
        delete(m.BrowserSession).where(
            m.BrowserSession.user_id == user_id
        )
    )

    db.commit()
