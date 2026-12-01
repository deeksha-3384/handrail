"""Browser authentication and CSRF protection."""

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db.session import get_db
from ..errors import HandrailError
from .sessions import SESSION_COOKIE, session_user


SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def require_browser_origin(request: Request) -> None:
    """Reject cross-origin browser write requests."""

    if request.method.upper() in SAFE_METHODS:
        return

    origin = request.headers.get("origin")

    if origin not in get_settings().cors_origins:
        raise HandrailError(
            403,
            "policy_blocked",
            "Untrusted request origin",
        )


def authenticated_user(
    request: Request,
    db: Session = Depends(get_db),
) -> str:
    require_browser_origin(request)

    return session_user(
        db,
        request.cookies.get(SESSION_COOKIE),
    )
