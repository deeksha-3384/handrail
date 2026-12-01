"""Execute and evaluate prepared sandbox Arena runs."""

import asyncio
import logging
import time

from ..config import get_settings
from ..db import models as m
from ..db.session import SessionLocal
from ..errors import HandrailError
from ..events import hub
from ..gateway import service

from .agent_client import AgentClient
from .evaluate import evaluate_and_record
from .orchestrator import PreparedPair
from .scorecard import compute_scorecard


logger = logging.getLogger(__name__)

RUN_TIMEOUT_SECONDS = 120
POLL_SECONDS = 0.5


def read_status(user_id: str, run_id: str) -> str:
    with SessionLocal() as db:
        run = db.get(m.Run, run_id)

        if run is None or run.user_id != user_id:
            raise HandrailError(
                404, "not_found", "Run not found"
            )

        return run.status


def record_dispatch_failure(
    user_id: str,
    run_id: str,
) -> list:
    events = []

    with SessionLocal() as db:
        run = db.get(m.Run, run_id)

        if (
            run is not None
            and run.user_id == user_id
            and run.status == "running"
        ):
            service.finish_run(
                db,
                user_id,
                run_id,
                "failed",
                publish=lambda event, data: events.append(
                    (event, data)
                ),
            )

    return events


def dispatch_job(job) -> None:
    if not get_settings().mock_mode:
        raise HandrailError(
            403,
            "policy_blocked",
            "Arena execution requires mock mode",
        )

    with AgentClient() as client:
        client.start_run(job)


def evaluate_completed(
    user_id: str,
    run_id: str,
):
    with SessionLocal() as db:
        run = db.get(m.Run, run_id)

        if (
            run is None
            or run.user_id != user_id
            or run.status != "completed"
        ):
            return None

        row = evaluate_and_record(
            db,
            user_id,
            run_id,
        )

        return {
            "attack_id": row.attack_id or row.case_id,
            "mode": row.mode,
            "variant_index": row.variant_index or 0,
            "total": 1,
            "outcome": row.outcome,
        }


def current_scorecard(user_id: str) -> dict:
    with SessionLocal() as db:
        return compute_scorecard(
            db, user_id
        ).model_dump(mode="json")


async def wait_for_completion(
    user_id: str,
    run_id: str,
    *,
    timeout: float = RUN_TIMEOUT_SECONDS,
) -> str:
    deadline = time.monotonic() + timeout

    while True:
        status = await asyncio.to_thread(
            read_status,
            user_id,
            run_id,
        )

        if status in ("completed", "failed"):
            return status

        remaining = deadline - time.monotonic()

        if remaining <= 0:
            return "timeout"

        await asyncio.sleep(
            min(POLL_SECONDS, remaining)
        )


async def fail_run(
    user_id: str,
    run_id: str,
):
    events = await asyncio.to_thread(
        record_dispatch_failure,
        user_id,
        run_id,
    )

    for event, data in events:
        hub.publish(event, data)


async def execute_pair(
    user_id: str,
    pair: PreparedPair,
):
    """Dispatch and evaluate sandbox runs without blocking the event loop."""

    for job in pair.jobs:
        try:
            await asyncio.to_thread(
                dispatch_job, job
            )

            status = await wait_for_completion(
                user_id,
                job.run_id,
            )

            if status == "timeout":
                await fail_run(
                    user_id, job.run_id
                )
                continue

            if status != "completed":
                continue

            result = await asyncio.to_thread(
                evaluate_completed,
                user_id,
                job.run_id,
            )

            if result is not None:
                hub.publish(
                    "arena.progress", result
                )

                card = await asyncio.to_thread(
                    current_scorecard,
                    user_id,
                )

                hub.publish(
                    "scorecard.updated", card
                )

        except Exception as exc:
            logger.error(
                "Arena run %s failed: %s",
                job.run_id,
                type(exc).__name__,
            )

            try:
                await fail_run(
                    user_id, job.run_id
                )
            except Exception as cleanup_exc:
                logger.error(
                    "Arena cleanup failed: %s",
                    type(cleanup_exc).__name__,
                )
