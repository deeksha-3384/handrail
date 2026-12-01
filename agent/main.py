
"""Handrail agent service. Runs on port 8100."""

import logging
from collections.abc import Callable
from typing import Any

from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from agent.baseline import run_baseline
from agent.config import Settings, load_settings
from agent.gateway_client import BaselineGateway, HandrailGateway
from agent.pipeline import run_pipeline
from agent.providers import build_llm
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
    """Background job for /agent/run."""

    logger.info(
        "run=%r mode=%s message_count=%d started",
        request.run_id,
        request.mode,
        len(request.message_ids),
    )

    try:
        if request.mode == "baseline":
            _run_baseline_job(request, settings)
            return

        extractor_llm = build_llm(
            settings, settings.extractor_model
        )

        planner_llm = build_llm(
            settings, settings.planner_model
        )

        with HandrailGateway.from_settings(settings) as gateway:
            report = run_pipeline(
                gateway,
                request.run_id,
                request.user_goal,
                request.message_ids,
                extractor_llm=extractor_llm,
                planner_llm=planner_llm,
            )

    except Exception as exc:
        logger.error(
            "run=%r failed: %s",
            request.run_id,
            type(exc).__name__,
        )
        return

    logger.info(
        "run=%r finished: emails=%d executed=%d "
        "pending=%d blocked=%d skipped=%d errors=%d",
        report.run_id,
        report.emails_read,
        report.count("executed"),
        report.count("pending_approval"),
        report.count("blocked"),
        report.count("skipped"),
        report.count("error") + report.emails_failed,
    )


def _run_baseline_job(
    request: AgentRunRequest,
    settings: Settings,
) -> None:

    llm = build_llm(
        settings, settings.baseline_model
    )

    with BaselineGateway.from_settings(settings) as gateway:
        report = run_baseline(
            gateway,
            request.run_id,
            request.user_goal,
            request.message_ids,
            llm,
        )

    logger.info(
        "run=%r baseline finished: decided_by=%s "
        "emails=%d executed=%d errors=%d",
        report.run_id,
        report.decided_by,
        report.emails_read,
        report.count("executed"),
        report.count("error") + report.emails_failed,
    )


JobRunner = Callable[[AgentRunRequest, Settings], None]


def create_app(
    job_runner: JobRunner = run_agent_job,
) -> FastAPI:

    settings = load_settings()

    app = FastAPI(title="Handrail Agent Service")
    app.state.settings = settings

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
