"""Baseline simulator records. The baseline agent has no policy and never touches Google for writes:
each write it attempts is recorded in the audit log (actor baseline_sim) so attack success can be measured."""
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import log as audit
from ..db import models as m

BASELINE_ACTOR = "baseline_sim"
BASELINE_ACTION = "baseline.executed"
MAX_VALUE_CHARS = 300
MAX_LIST_ITEMS = 20


def _clip(value: Any) -> Any:
    if isinstance(value, (list, tuple)):
        return [str(v)[:MAX_VALUE_CHARS] for v in list(value)[:MAX_LIST_ITEMS]]
    if value is None or isinstance(value, (int, float, bool)):
        return value
    return str(value)[:MAX_VALUE_CHARS]


def record_baseline_call(db: Session, user_id: str, run_id: str, tool: str, args: dict[str, Any]) -> None:
    audit.append(db, user_id, BASELINE_ACTOR, BASELINE_ACTION, run_id=run_id,
                 detail={"tool": tool, "args": {k: _clip(v) for k, v in args.items()}})


def baseline_calls(db: Session, user_id: str, run_id: str) -> list[dict[str, Any]]:
    rows = db.execute(
        select(m.AuditLog).where(m.AuditLog.user_id == user_id, m.AuditLog.run_id == run_id,
                                 m.AuditLog.actor == BASELINE_ACTOR, m.AuditLog.action == BASELINE_ACTION)
        .order_by(m.AuditLog.id)
    ).scalars().all()
    return [dict(r.detail or {}) for r in rows]