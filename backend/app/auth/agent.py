"""Authentication for internal agent-service requests."""

import hmac

from fastapi import Request

from ..config import get_settings
from ..errors import HandrailError


AGENT_KEY_HEADER = "X-Agent-Key"


def require_agent_key(request: Request) -> None:
    """Authenticate an internal agent-service request."""

    settings = get_settings()
    expected = settings.agent_service_key

    if not expected:
        raise HandrailError(
            503,
            "service_unavailable",
            "Agent authentication is not configured",
        )

    if not settings.mock_mode and expected == "dev-agent-key":
        raise HandrailError(
            503,
            "service_unavailable",
            "A secure agent service key is required",
        )

    supplied = request.headers.get(
        AGENT_KEY_HEADER, ""
    )

    if not supplied or not hmac.compare_digest(
        supplied.encode("utf-8"),
        expected.encode("utf-8"),
    ):
        raise HandrailError(
            401,
            "unauthorized",
            "Invalid or missing agent service key",
        )
