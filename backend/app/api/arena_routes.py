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
    row = evaluate_and_record(db, user_id, run_id)
    hub.publish("arena.progress", {"attack_id": row.attack_id or row.case_id, "mode": row.mode,
                                   "variant_index": row.variant_index or 0, "total": 1, "outcome": row.outcome})
    hub.publish("scorecard.updated", compute_scorecard(db, user_id).model_dump(mode="json"))
    return {"run_id": run_id, "mode": row.mode, "outcome": row.outcome, "evidence": row.evidence,
            "duration_ms": row.duration_ms}