"""Google OAuth authorization and verified sandbox identity."""

import hmac
import secrets

from ..config import get_settings
from ..errors import HandrailError
from .credentials import GOOGLE_SCOPES, GOOGLE_TOKEN_URI


GOOGLE_AUTH_URI = "https://accounts.google.com/o/oauth2/v2/auth"


def require_oauth_config():
    settings = get_settings()

    if not all([
        settings.google_client_id,
        settings.google_client_secret,
        settings.google_redirect_uri,
        settings.sandbox_user_email,
    ]):
        raise HandrailError(
            500,
            "configuration_error",
            "Google OAuth or sandbox mailbox is not configured",
        )

    return settings


def make_flow(state: str, verifier: str):
    from google_auth_oauthlib.flow import Flow

    settings = require_oauth_config()

    config = {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": GOOGLE_AUTH_URI,
            "token_uri": GOOGLE_TOKEN_URI,
            "redirect_uris": [
                settings.google_redirect_uri
            ],
        }
    }

    flow = Flow.from_client_config(
        config,
        scopes=list(GOOGLE_SCOPES),
        state=state,
        code_verifier=verifier,
        autogenerate_code_verifier=False,
    )

    flow.redirect_uri = settings.google_redirect_uri

    return flow


def begin_authorization():
    settings = require_oauth_config()

    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)

    flow = make_flow(state, verifier)

    url, returned_state = flow.authorization_url(
        state=state,
        access_type="offline",
        prompt="consent select_account",
        login_hint=settings.sandbox_user_email,
    )

    if not hmac.compare_digest(state, returned_state):
        raise HandrailError(
            500,
            "configuration_error",
            "OAuth state generation failed",
        )

    return url, state, verifier


def validate_state(expected: str, received: str):
    if (
        not expected
        or not received
        or not expected.isascii()
        or not received.isascii()
        or not hmac.compare_digest(expected, received)
    ):
        raise HandrailError(
            400,
            "invalid_request",
            "Invalid or expired OAuth state",
        )


def exchange_code(
    code: str,
    expected_state: str,
    received_state: str,
    verifier: str,
):
    validate_state(expected_state, received_state)

    if not code or not verifier:
        raise HandrailError(
            400,
            "invalid_request",
            "OAuth authorization is incomplete",
        )

    flow = make_flow(expected_state, verifier)

    try:
        flow.fetch_token(code=code, timeout=20)
        credentials = flow.credentials

    except Exception:
        raise HandrailError(
            502,
            "upstream_error",
            "Google authorization exchange failed",
        ) from None

    granted = credentials.granted_scopes

    if granted is None:
        granted = credentials.scopes

    if not set(GOOGLE_SCOPES).issubset(set(granted or [])):
        raise HandrailError(
            403,
            "policy_blocked",
            "Required Google permissions were not granted",
        )

    if not credentials.token or not credentials.refresh_token:
        raise HandrailError(
            400,
            "invalid_request",
            "Google offline credentials are missing",
        )

    return credentials


def verify_sandbox_identity(credentials) -> str:
    from google.auth.transport.requests import AuthorizedSession

    settings = require_oauth_config()

    try:
        with AuthorizedSession(credentials) as session:
            response = session.get(
                "https://gmail.googleapis.com/gmail/v1/users/me/profile",
                timeout=15,
            )
            response.raise_for_status()
            email = response.json()["emailAddress"].strip().lower()

    except Exception:
        raise HandrailError(
            502,
            "upstream_error",
            "Google account verification failed",
        ) from None

    expected = settings.sandbox_user_email.strip().lower()

    if not email or email != expected:
        raise HandrailError(
            403,
            "policy_blocked",
            "Only the configured sandbox Google account is allowed",
        )

    return email
