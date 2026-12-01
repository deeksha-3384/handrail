from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from contracts.schemas import HealthOut

from .config import get_settings
from .errors import STATUS_TO_CODE, HandrailError, error_response

settings = get_settings()

import os

_mcp_enabled = (
    os.getenv("HANDRAIL_MCP_ENABLED") == "true"
    and settings.mock_mode
    and settings.real_gateway
    and settings.app_env == "local"
)

if _mcp_enabled:
    from .mcp_gateway import mcp_app, mcp_lifespan

    app = FastAPI(
        title="Handrail Backend",
        version="1.1.0",
        lifespan=mcp_lifespan,
    )
    app.mount("/external", mcp_app)
else:
    app = FastAPI(title="Handrail Backend", version="1.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def restrict_agent_requests(request: Request, call_next):
    if _mcp_enabled:
        path = request.url.path.rstrip("/")
        if path != "/external/mcp":
            if "Authorization" in request.headers:
                return error_response(
                    403,
                    "policy_blocked",
                    "External credentials cannot authorize REST operations",
                )

    if "X-Agent-Key" in request.headers:
        path = request.url.path.rstrip("/")

        allowed = {
            "/v1/runs",
            "/v1/tools/call",
            "/v1/baseline/tools/call",
        }

        parts = path.split("/")

        is_finish = (
            len(parts) == 5
            and parts[1] == "v1"
            and parts[2] == "runs"
            and bool(parts[3])
            and parts[4] == "finish"
        )

        if not get_settings().real_gateway or (
            (path not in allowed and not is_finish)
            or request.method != "POST"
        ):
            return error_response(
                403,
                "policy_blocked",
                "Agent access is not permitted for this endpoint",
            )

    return await call_next(request)


v1 = APIRouter(prefix="/v1")


@v1.get("/healthz", response_model=HealthOut)
def healthz() -> HealthOut:
    return HealthOut(mock_mode=settings.mock_mode)


app.include_router(v1)

if not settings.mock_mode:
    from .api import auth_routes

    app.include_router(auth_routes.router, prefix="/v1")
if settings.real_gateway:
    from .api import arena_routes, routes

    app.include_router(routes.router, prefix="/v1")
    app.include_router(arena_routes.router, prefix="/v1")

if settings.mock_mode:
    # Phase 3 stubs. Real routers replace these route by route in later phases.
    from .api import stubs

    app.include_router(stubs.router, prefix="/v1")


@app.get("/healthz", response_model=HealthOut, include_in_schema=False)
def healthz_alias() -> HealthOut:
    return HealthOut(mock_mode=settings.mock_mode)


@app.exception_handler(HandrailError)
async def handrail_error_handler(_: Request, exc: HandrailError):
    return error_response(exc.status_code, exc.code, exc.message, exc.details)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError):
    # Report only where and why validation failed; never echo submitted values.
    problems = [{"loc": [str(p) for p in e.get("loc", [])], "msg": e.get("msg", "")} for e in exc.errors()]
    return error_response(400, "invalid_request", "Request validation failed", {"errors": problems})


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(_: Request, exc: StarletteHTTPException):
    code = STATUS_TO_CODE.get(exc.status_code, "invalid_request" if exc.status_code < 500 else "upstream_error")
    return error_response(exc.status_code, code, str(exc.detail))