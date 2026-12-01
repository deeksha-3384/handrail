"""Encrypted Google credential storage and refresh."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import models as m
from ..db.models import utcnow
from ..db.session import SessionLocal
from ..errors import HandrailError
from ..ids import new_id
from .crypto import encrypt_token, decrypt_token


GOOGLE_SCOPES = (
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.insert",
    "https://www.googleapis.com/auth/calendar.events",
)

GOOGLE_TOKEN_URI = "https://oauth2.googleapis.com/token"


def active_connection(
    db: Session,
    user_id: str,
    lock: bool = False,
) -> m.Connection | None:
    query = (
        select(m.Connection)
        .where(
            m.Connection.user_id == user_id,
            m.Connection.app == "google",
            m.Connection.revoked_at.is_(None),
        )
        .order_by(
            m.Connection.created_at.desc(),
            m.Connection.id.desc(),
        )
        .limit(1)
    )

    if lock:
        query = query.with_for_update()

    return db.execute(query).scalar_one_or_none()


def save_credentials(
    db: Session,
    user_id: str,
    credentials: Any,
) -> m.Connection:
    """Save credentials for an existing backend user."""

    if db.get(m.User, user_id) is None:
        raise HandrailError(
            404, "not_found", "User not found"
        )

    granted = credentials.granted_scopes
    if granted is None:
        granted = credentials.scopes

    scopes = set(granted or [])

    if not set(GOOGLE_SCOPES).issubset(scopes):
        raise HandrailError(
            403,
            "invalid_request",
            "Required Google permissions were not granted",
        )

    if not credentials.token or not credentials.refresh_token:
        raise HandrailError(
            400,
            "invalid_request",
            "Google offline credentials are missing",
        )

    payload = {
        "token": credentials.token,
        "refresh_token": credentials.refresh_token,
        "expiry": (
            credentials.expiry.isoformat()
            if credentials.expiry else None
        ),
    }

    encrypted = encrypt_token(payload)

    # Serialize connection changes for this user on PostgreSQL.
    db.execute(
        select(m.User)
        .where(m.User.id == user_id)
        .with_for_update()
    ).scalar_one()

    rows = db.execute(
        select(m.Connection).where(
            m.Connection.user_id == user_id,
            m.Connection.app == "google",
            m.Connection.revoked_at.is_(None),
        )
    ).scalars().all()

    for old in rows:
        old.revoked_at = utcnow()
        old.encrypted_token = None

    connection = m.Connection(
        id=new_id("conn"),
        user_id=user_id,
        app="google",
        scopes=sorted(scopes),
        encrypted_token=encrypted,
    )

    db.add(connection)
    db.commit()

    return connection


def load_credentials(
    db: Session,
    user_id: str,
) -> Any:
    """Load and refresh credentials for one backend user."""

    from datetime import datetime, timezone
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request

    # Lock in the same order as save_credentials.
    db.execute(
        select(m.User)
        .where(m.User.id == user_id)
        .with_for_update()
    ).scalar_one_or_none()

    row = active_connection(db, user_id, lock=True)

    if row is None or not row.encrypted_token:
        raise HandrailError(
            401, "unauthorized", "Google is not connected"
        )

    if not set(GOOGLE_SCOPES).issubset(set(row.scopes or [])):
        raise HandrailError(
            401,
            "unauthorized",
            "Google permissions are incomplete; reconnect",
        )

    settings = get_settings()

    if not settings.google_client_id or not settings.google_client_secret:
        raise HandrailError(
            500,
            "configuration_error",
            "Google OAuth is not configured",
        )

    payload = decrypt_token(row.encrypted_token)

    try:
        expiry = None

        if payload.get("expiry"):
            expiry = datetime.fromisoformat(payload["expiry"])

            if expiry.tzinfo is not None:
                expiry = expiry.astimezone(
                    timezone.utc
                ).replace(tzinfo=None)

        credentials = Credentials(
            token=payload["token"],
            refresh_token=payload["refresh_token"],
            token_uri=GOOGLE_TOKEN_URI,
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            scopes=list(row.scopes),
            expiry=expiry,
        )
    except (KeyError, TypeError, ValueError):
        raise HandrailError(
            500,
            "credential_error",
            "Stored Google credentials are invalid",
        ) from None

    if not credentials.valid or credentials.expiry is None:
        try:
            credentials.refresh(Request())
        except Exception:
            raise HandrailError(
                502,
                "upstream_error",
                "Google token refresh failed; reconnect if needed",
            ) from None

        granted = credentials.granted_scopes
        if granted is not None:
            if not set(GOOGLE_SCOPES).issubset(set(granted)):
                raise HandrailError(
                    401,
                    "unauthorized",
                    "Google permissions changed; reconnect",
                )

        if not credentials.valid or not credentials.refresh_token:
            raise HandrailError(
                502,
                "upstream_error",
                "Google returned unusable credentials",
            )

        row.encrypted_token = encrypt_token({
            "token": credentials.token,
            "refresh_token": credentials.refresh_token,
            "expiry": (
                credentials.expiry.isoformat()
                if credentials.expiry else None
            ),
        })

        db.commit()

    return credentials


def credentials_provider(user_id: str) -> Any:
    """Integration-layer provider. Accepts backend user IDs only."""

    with SessionLocal() as db:
        return load_credentials(db, user_id)
