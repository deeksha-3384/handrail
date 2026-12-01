"""Contract error format: {"error": {"code", "message", "details"}}."""
from typing import Any

from fastapi.responses import JSONResponse

STATUS_TO_CODE = {
    400: "invalid_request",
    401: "unauthorized",
    403: "policy_blocked",
    404: "not_found",
    409: "conflict",
    429: "rate_limited",
    502: "upstream_error",
}


class HandrailError(Exception):
    def __init__(self, status_code: int, code: str, message: str, details: dict[str, Any] | None = None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(message)


def error_response(status_code: int, code: str, message: str, details: dict[str, Any] | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "details": details or {}}},
    )