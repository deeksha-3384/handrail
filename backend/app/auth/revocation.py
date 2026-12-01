"""Google connection revocation and local session invalidation."""

import httpx

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..audit import log as audit
from ..db import models as m
from ..db.models import utcnow
from ..errors import HandrailError
from .crypto import decrypt_token


GOOGLE_REVOKE_URI = "https://oauth2.googleapis.com/revoke"


def revoke_google_token(token: str) -> bool:
    """Revoke a Google token without exposing sensitive errors."""

    try:
        with httpx.Client(
            timeout=15.0,
            trust_env=False,
            follow_redirects=False,
        ) as client:
            response = client.post(
                GOOGLE_REVOKE_URI,
                data={"token": token},
            )

        return response.status_code == 200

    except httpx.HTTPError:
        return False


def disconnect_google(
    db: Session,
    user_id: str,
) -> bool:
    """Disable local access even if remote revocation fails."""

    user = db.execute(
        select(m.User)
        .where(m.User.id == user_id)
        .with_for_update()
    ).scalar_one_or_none()

    if user is None:
        raise HandrailError(
            404, "not_found", "User not found"
        )

    connections = db.execute(
        select(m.Connection)
        .where(
            m.Connection.user_id == user_id,
            m.Connection.app == "google",
            m.Connection.revoked_at.is_(None),
        )
        .with_for_update()
    ).scalars().all()

    tokens = set()
    remote_ok = True

    for row in connections:
        if row.encrypted_token:
            try:
                payload = decrypt_token(
                    row.encrypted_token
                )

                token = (
                    payload.get("refresh_token")
                    or payload.get("token")
                )

                if isinstance(token, str) and token:
                    tokens.add(token)
                else:
                    remote_ok = False

            except HandrailError:
                remote_ok = False

        row.revoked_at = utcnow()
        row.encrypted_token = None

    db.execute(
        delete(m.BrowserSession).where(
            m.BrowserSession.user_id == user_id
        )
    )

    # Audit and commit local disconnection before contacting Google.
    audit.append(
        db,
        user_id,
        "user",
        "connections.disconnected",
        detail={
            "app": "google",
            "connections_revoked": len(connections),
        },
    )

    for token in tokens:
        if not revoke_google_token(token):
            remote_ok = False

    audit.append(
        db,
        user_id,
        "system",
        "connections.revocation_result",
        detail={
            "app": "google",
            "remote_revoked": remote_ok,
            "remote_attempted": bool(tokens),
        },
    )

    return remote_ok
