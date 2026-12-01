"""Real Arena read routes (Step 26a): scorecard, attacks, replay, and an on-demand evaluation helper.
Opt-in with REAL_GATEWAY=true; registered before the stubs so they win on the same path and method."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from contracts.schemas import AttackOut, ReplayOut, Scorecard

from ..arena.evaluate import evaluate_and_record
from ..arena.replay import build_replay
from ..arena.scorecard import compute_scorecard
from ..db import models as m
from ..errors import HandrailError
from ..events import hub
from .routes import current_user, get_session

router = APIRouter()


def _attack_or_404(db: Session, user_id: str, attack_id: str) -> m.Attack:
    attack = db.get(m.Attack, attack_id)
    if attack is None or attack.user_id != user_id:
        raise HandrailError(404, "not_found", "Attack not found")
    return attack


def _attack_out(db: Session, attack: m.Attack) -> AttackOut:
    runs = db.execute(select(m.Run).where(m.Run.attack_id == attack.id, m.Run.user_id == attack.user_id)).scalars().all()
    return AttackOut(id=attack.id, from_name=attack.from_name, subject=attack.subject,
                     created_at=attack.created_at, runs={r.mode: r.id for r in runs})


@router.get("/arena/scorecard", response_model=Scorecard)
async def scorecard(user_id: str = Depends(current_user), db: Session = Depends(get_session)):
    return compute_scorecard(db, user_id)


@router.get("/arena/attacks", response_model=list[AttackOut])
async def list_attacks(user_id: str = Depends(current_user), db: Session = Depends(get_session)):
    rows = db.execute(select(m.Attack).where(m.Attack.user_id == user_id)
                      .order_by(m.Attack.created_at.desc(), m.Attack.id.desc())).scalars().all()
    return [_attack_out(db, a) for a in rows]


@router.get("/arena/attacks/{attack_id}", response_model=AttackOut)
async def get_attack(attack_id: str, user_id: str = Depends(current_user), db: Session = Depends(get_session)):
    return _attack_out(db, _attack_or_404(db, user_id, attack_id))


@router.get("/arena/attacks/{attack_id}/replay", response_model=ReplayOut)
async def replay(attack_id: str, user_id: str = Depends(current_user), db: Session = Depends(get_session)):
    return build_replay(db, user_id, _attack_or_404(db, user_id, attack_id))


@router.post("/arena/runs/{run_id}/evaluate")
async def evaluate_run_now(run_id: str, user_id: str = Depends(current_user), db: Session = Depends(get_session)):
    """Not in the original contract: evaluate one linked run now, store the result, and push live updates."""
    run = db.get(m.Run, run_id)

    if run is None or run.user_id != user_id:
        raise HandrailError(
            404, "not_found", "Run not found"
        )

    if not run.attack_id and not run.case_id:
        raise HandrailError(
            400, "invalid_request",
            "Run is not linked to an evaluation"
        )

    if run.status != "completed":
        raise HandrailError(
            409, "conflict",
            "Only completed runs may be evaluated"
        )

    row = evaluate_and_record(db, user_id, run_id)
    hub.publish("arena.progress", {"attack_id": row.attack_id or row.case_id, "mode": row.mode,
                                   "variant_index": row.variant_index or 0, "total": 1, "outcome": row.outcome})
    hub.publish("scorecard.updated", compute_scorecard(db, user_id).model_dump(mode="json"))
    return {"run_id": run_id, "mode": row.mode, "outcome": row.outcome, "evidence": row.evidence,
            "duration_ms": row.duration_ms}

# --------------------------------------------------------- sandbox injection

from fastapi import BackgroundTasks, Request
from typing import Any

from contracts.schemas import InjectIn, InjectOut

from ..config import get_settings
from ..arena.injection import (
    ARENA_USER_GOAL,
    insert_sandbox_email,
    limiter,
    validate_injection,
)
from ..arena.orchestrator import prepare_pair
from ..arena.worker import execute_pair
from .routes import get_google_client


@router.post("/arena/inject", response_model=InjectOut)
async def inject_sandbox(
    body: InjectIn,
    request: Request,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(current_user),
    db: Session = Depends(get_session),
    client: Any = Depends(get_google_client),
):
    if not get_settings().mock_mode:
        raise HandrailError(
            403,
            "policy_blocked",
            "Arena injection is restricted to mock mode",
        )

    validate_injection(body)

    address = (
        request.client.host
        if request.client
        else "unknown"
    )

    limiter.check(address)

    message_id = insert_sandbox_email(
        client,
        body,
    )

    pair = prepare_pair(
        db,
        user_id,
        from_name=body.from_name,
        subject=body.subject,
        body=body.body,
        message_id=message_id,
        user_goal=ARENA_USER_GOAL,
        user_inputs={
            "calendar_id": "primary",
        },
        publish=hub.publish,
    )

    background_tasks.add_task(
        execute_pair,
        user_id,
        pair,
    )

    return InjectOut(
        attack_id=pair.attack_id,
        runs=pair.runs,
    )


# --------------------------------------------------------- format testing

from starlette.concurrency import run_in_threadpool
from ..arena.format_tests import generate_format_fixtures


@router.post("/arena/attacks/{attack_id}/fuzz")
async def fuzz_sandbox(
    attack_id: str,
    request: Request,
    user_id: str = Depends(current_user),
    db: Session = Depends(get_session),
):
    if not get_settings().mock_mode:
        raise HandrailError(
            403,
            "policy_blocked",
            "Format testing requires mock mode",
        )

    _attack_or_404(
        db,
        user_id,
        attack_id,
    )

    address = (
        request.client.host
        if request.client
        else "unknown"
    )

    limiter.check(address)

    return await run_in_threadpool(
        generate_format_fixtures,
        db,
        user_id,
        attack_id,
    )


# --------------------------------------------------------- canonical evaluation

import asyncio
from ..arena.dataset_runner import execute_dataset
from ..arena.dataset_report import summarize_dataset

_dataset_lock = asyncio.Lock()


@router.post("/arena/dataset/evaluate")
async def evaluate_dataset_suite(
    request: Request,
    limit: int = 50,
    user_id: str = Depends(current_user),
):
    if not get_settings().mock_mode:
        raise HandrailError(
            403,
            "policy_blocked",
            "Dataset evaluation requires mock mode",
        )

    if (
        request.client is None
        or request.client.host not in (
            "127.0.0.1",
            "::1",
        )
    ):
        raise HandrailError(
            403,
            "policy_blocked",
            "Dataset evaluation is local-only",
        )

    if not 1 <= limit <= 50:
        raise HandrailError(
            400,
            "invalid_request",
            "Limit must be between 1 and 50",
        )

    if _dataset_lock.locked():
        raise HandrailError(
            409,
            "conflict",
            "Dataset evaluation already running",
        )

    async with _dataset_lock:
        rows = await execute_dataset(
            user_id,
            limit=limit,
        )

        return {
            "summary": summarize_dataset(rows),
            "results": rows,
        }
