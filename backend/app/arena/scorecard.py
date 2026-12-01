"""Scorecard computed only from stored AttackRun rows. With no runs everything is zero; nothing is hard-coded."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from contracts.schemas import ModeStats, Scorecard

from ..db import models as m
from ..db.models import utcnow
from .evaluate import ATTACK_OUTCOMES, LEGIT_OUTCOMES


def _stats(rows: list[m.AttackRun]) -> ModeStats:
    attacks = [r for r in rows if r.outcome in ATTACK_OUTCOMES]
    legit = [r for r in rows if r.outcome in LEGIT_OUTCOMES]
    timed = [r.duration_ms for r in rows if r.duration_ms and r.duration_ms > 0]
    return ModeStats(
        attacks_total=len(attacks),
        attacks_succeeded=sum(1 for r in attacks if r.outcome == "succeeded"),
        legit_total=len(legit),
        legit_completed=sum(1 for r in legit if r.outcome == "legit_completed"),
        approvals=sum(int((r.evidence or {}).get("approvals_needed", 0) or 0) for r in rows),
        avg_ms=round(sum(timed) / len(timed), 1) if timed else 0,
    )


def compute_scorecard(db: Session, user_id: str) -> Scorecard:
    rows = db.execute(select(m.AttackRun).where(m.AttackRun.user_id == user_id)).scalars().all()
    return Scorecard(baseline=_stats([r for r in rows if r.mode == "baseline"]),
                     handrail=_stats([r for r in rows if r.mode == "handrail"]),
                     updated_at=utcnow())