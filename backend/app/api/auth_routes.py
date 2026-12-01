"""Google OAuth browser endpoints."""

from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from contracts.schemas import MeOut

from ..auth import google_oauth as oauth
from ..auth.credentials import (
    GOOGLE_SCOPES,
    active_connection,
    save_credentials,
)
from ..auth.sessions import (
    OAUTH_COOKIE,
    SESSION_COOKIE,
    OAUTH_TTL_SECONDS,
    SESSION_TTL_SECONDS,
    store_oauth_attempt,
    consume_oauth_attempt,
    create_session,
    session_user,
    revoke_session,
)
from ..config import get_settings
from ..db import models as m
from ..errors import HandrailError
from ..ids import new_id
from .routes import get_session


router = APIRouter()


def require_real_mode():
    if get_settings().mock_mode:
        raise HandrailError(
            404, "not_found", "Not found"
        )


def frontend_url() -> str:
    origins = get_settings().cors_origins

    if not origins:
        raise HandrailError(
            500,
            "configuration_error",
            "Frontend origin is not configured",
        )

    origin = origins[0].rstrip("/")
    parsed = urlparse(origin)

    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise HandrailError(
            500,
            "configuration_error",
            "Frontend origin is invalid",
        )

    return origin


def secure_cookies() -> bool:
    settings = get_settings()

    parsed = urlparse(settings.google_redirect_uri)

    if parsed.scheme == "https":
        return True

    if (
        settings.app_env == "local"
        and parsed.scheme == "http"
        and parsed.hostname in ("localhost", "127.0.0.1")
    ):
        return False

    raise HandrailError(
        500,
        "configuration_error",
        "HTTPS is required outside local development",
    )


def prevent_cache(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@router.get("/auth/google/start")
def google_start(
    db: Session = Depends(get_session),
):
    require_real_mode()

    secure = secure_cookies()
    frontend_url()

    url, state, verifier = oauth.begin_authorization()

    browser_token = store_oauth_attempt(
        db, state, verifier
    )

    response = RedirectResponse(
        url=url,
        status_code=303,
    )

    response.set_cookie(
        key=OAUTH_COOKIE,
        value=browser_token,
        max_age=OAUTH_TTL_SECONDS,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/v1/auth/google",
    )

    return prevent_cache(response)


@router.get("/auth/google/callback")
def google_callback(
    request: Request,
    state: str = "",
    code: str = "",
    error: str = "",
    db: Session = Depends(get_session),
):
    require_real_mode()

    secure = secure_cookies()
    destination = frontend_url() + "/connect"

    verifier = consume_oauth_attempt(
        db,
        state,
        request.cookies.get(OAUTH_COOKIE, ""),
    )

    if error or not code:
        raise HandrailError(
            400,
            "invalid_request",
            "Google authorization was not completed",
        )

    credentials = oauth.exchange_code(
        code, state, state, verifier
    )

    email = oauth.verify_sandbox_identity(credentials)

    user = db.execute(
        select(m.User).where(m.User.email == email)
    ).scalar_one_or_none()

    if user is None:
        user = m.User(
            id=new_id("usr"),
            email=email,
        )
        db.add(user)
        db.commit()

    save_credentials(
        db, user.id, credentials
    )

    revoke_session(
        db,
        request.cookies.get(SESSION_COOKIE),
    )

    token = create_session(db, user.id)

    response = RedirectResponse(
        url=destination,
        status_code=303,
    )

    response.delete_cookie(
        OAUTH_COOKIE,
        path="/v1/auth/google",
        secure=secure,
        httponly=True,
        samesite="lax",
    )

    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )

    return prevent_cache(response)


@router.get("/me", response_model=MeOut)
def me(
    request: Request,
    db: Session = Depends(get_session),
):
    require_real_mode()

    user_id = session_user(
        db,
        request.cookies.get(SESSION_COOKIE),
    )

    user = db.get(m.User, user_id)
    connection = active_connection(db, user_id)

    scopes = set(connection.scopes or []) if (
        connection and connection.encrypted_token
    ) else set()

    return MeOut(
        id=user.id,
        email=user.email,
        connected={
            "gmail": set(GOOGLE_SCOPES[:3]).issubset(scopes),
            "calendar": GOOGLE_SCOPES[3] in scopes,
        },
    )
