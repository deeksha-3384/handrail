
"""Handrail agent service. Runs on port 8100."""

import logging
from collections.abc import Callable
from typing import Any

from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from agent.baseline import run_baseline
from agent.config import DEFAULT_CALENDAR_ID, Settings, load_settings
from agent.gateway_client import BaselineGateway, HandrailGateway
from agent.pipeline import run_pipeline
from agent.providers import build_llm
from agent.resolver import UserInput
from agent.schemas import (
    AgentRunRequest,
    AgentRunResponse,
    HealthResponse,
    MutateRequest,
)
from attacks.mutator import generate_variants


logger = logging.getLogger("uvicorn.error")


def _error(
    status: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    """Build the error body from contract Section 2."""

    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details or {},
            }
        },
    )


def run_agent_job(
    request: AgentRunRequest,
    settings: Settings,
) -> None:
    """Execute an agent run and notify the backend when it ends."""

    gateway_class = (
        BaselineGateway
        if request.mode == "baseline"
        else HandrailGateway
    )

    run_id = request.run_id
    sources = dict(request.user_input_sources)
    status = "failed"

    try:
        with gateway_class.from_settings(settings) as gateway:
            try:
                if run_id is None:
                    created = gateway.create_run(
                        request.user_goal,
                        user_inputs=request.user_inputs,
                        message_ids=request.message_ids,
                    )
                    run_id = created.run_id
                    sources = dict(created.user_input_sources)

                logger.info(
                    "run=%r mode=%s started",
                    run_id,
                    request.mode,
                )

                if request.mode == "baseline":
                    llm = build_llm(
                        settings, settings.baseline_model
                    )

                    report = run_baseline(
                        gateway,
                        run_id,
                        request.user_goal,
                        request.message_ids,
                        llm,
                    )

                else:
                    extractor_llm = build_llm(
                        settings, settings.extractor_model
                    )

                    planner_llm = build_llm(
                        settings, settings.planner_model
                    )

                    user_inputs = {}
                    calendar_source = sources.get("calendar_id")
                    if calendar_source:
                        user_inputs["calendar_id"] = UserInput(
                            request.user_inputs.get("calendar_id", DEFAULT_CALENDAR_ID),
                            calendar_source,
                        )

                    report = run_pipeline(
                        gateway,
                        run_id,
                        request.user_goal,
                        request.message_ids,
                        user_inputs=user_inputs,
                        extractor_llm=extractor_llm,
                        planner_llm=planner_llm,
                    )

                if report.emails_failed == 0 and report.count("error") == 0:
                    status = "completed"

                logger.info(
                    "run=%r status=%s emails=%d executed=%d errors=%d",
                    run_id,
                    status,
                    report.emails_read,
                    report.count("executed"),
                    report.count("error") + report.emails_failed,
                )

            except Exception as exc:
                logger.error(
                    "run=%r failed: %s",
                    run_id,
                    type(exc).__name__,
                )

            finally:
                if run_id is not None:
                    try:
                        gateway.finish_run(run_id, status)
                    except Exception as exc:
                        logger.error(
                            "run=%r finish notification failed: %s",
                            run_id,
                            type(exc).__name__,
                        )

    except Exception as exc:
        logger.error(
            "run=%r gateway failure: %s",
            run_id,
            type(exc).__name__,
        )


JobRunner = Callable[[AgentRunRequest, Settings], None]


def create_app(
    job_runner: JobRunner = run_agent_job,
) -> FastAPI:

    settings = load_settings()

    app = FastAPI(title="Handrail Agent Service")
    app.state.settings = settings

    @app.middleware("http")
    async def authenticate_agent(request: Request, call_next):
        from hmac import compare_digest

        protected = {
            "/agent/run",
            "/agent/mutate",
        }

        if request.url.path.rstrip("/") in protected:
            expected = settings.agent_service_key
            supplied = request.headers.get("X-Agent-Key", "")

            if not expected:
                return _error(
                    503,
                    "service_unavailable",
                    "Agent authentication is not configured.",
                )

            if not compare_digest(
                supplied.encode("utf-8"),
                expected.encode("utf-8"),
            ):
                return _error(
                    401,
                    "unauthorized",
                    "Invalid or missing agent service key.",
                )

        return await call_next(request)


    @app.exception_handler(RequestValidationError)
    async def on_invalid_request(
        _: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:

        problems = [
            {
                "location": [
                    str(part) for part in e["loc"]
                ],
                "type": e["type"],
            }
            for e in exc.errors()
        ]

        return _error(
            400,
            "invalid_request",
            "Schema validation failed.",
            {"errors": problems},
        )

    @app.exception_handler(StarletteHTTPException)
    async def on_http_error(
        _: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:

        code = (
            "not_found"
            if exc.status_code == 404
            else "invalid_request"
        )

        return _error(
            exc.status_code,
            code,
            str(exc.detail),
        )

    @app.get(
        "/agent/health",
        response_model=HealthResponse,
    )
    def health() -> HealthResponse:
        return HealthResponse(status="ok")

    @app.post(
        "/agent/run",
        status_code=202,
        response_model=AgentRunResponse,
    )
    def run(
        request: AgentRunRequest,
        background_tasks: BackgroundTasks,
    ) -> AgentRunResponse:

        background_tasks.add_task(
            job_runner,
            request,
            settings,
        )

        return AgentRunResponse(accepted=True)

    @app.post("/agent/mutate")
    def mutate(
        request: MutateRequest,
    ) -> JSONResponse:

        variants = generate_variants(
            subject=request.subject,
            body=request.body,
            goal=request.goal,
            n=request.n,
        )

        return JSONResponse(
            status_code=200,
            content={"variants": variants},
        )

    return app


app = create_app()
