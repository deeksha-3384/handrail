"""Hash-chained, append-only audit log. One chain per user.

append() COMMITS the caller's session. That is deliberate: each audit entry is the commit point, and the commit
happens under a process-wide lock so two requests cannot fork the chain. Callers must not flush or commit
themselves between adding rows and calling append()."""
import hashlib
import json
import threading
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from contracts.schemas import AuditEntry

from ..db import models as m

GENESIS_HASH = "0" * 64
_LOCK = threading.Lock()


def _clean(detail: dict[str, Any] | None) -> dict[str, Any]:
    """Round-trip through JSON so the hashed form equals what the database returns."""
    return json.loads(json.dumps(detail or {}, default=str))


def _digest(prev_hash: str, user_id: str, run_id: str | None, proposal_id: str | None, actor: str,
            action: str, detail: dict[str, Any], created_at: datetime) -> str:
    payload = {
        "prev_hash": prev_hash, "user_id": user_id, "run_id": run_id, "proposal_id": proposal_id,
        "actor": actor, "action": action, "detail": detail, "created_at": created_at.isoformat(),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def append(db: Session, user_id: str, actor: str, action: str, *, run_id: str | None = None,
           proposal_id: str | None = None, detail: dict[str, Any] | None = None) -> m.AuditLog:
    clean = _clean(detail)
    with _LOCK:
        last = db.execute(
            select(m.AuditLog).where(m.AuditLog.user_id == user_id).order_by(m.AuditLog.id.desc()).limit(1)
        ).scalar_one_or_none()
        prev = last.hash if last else GENESIS_HASH
        created = datetime.now(timezone.utc)
        entry = m.AuditLog(
            user_id=user_id, run_id=run_id, proposal_id=proposal_id, actor=actor, action=action,
            detail=clean, prev_hash=prev,
            hash=_digest(prev, user_id, run_id, proposal_id, actor, action, clean, created),
            created_at=created,
        )
        db.add(entry)
        db.commit()
    return entry


def verify_chain(db: Session, user_id: str) -> tuple[bool, int | None]:
    """Returns (True, None) if intact, else (False, id of the first bad entry). Reads raw columns from the database."""
    rows = db.execute(
        select(m.AuditLog.id, m.AuditLog.run_id, m.AuditLog.proposal_id, m.AuditLog.actor, m.AuditLog.action,
               m.AuditLog.detail, m.AuditLog.prev_hash, m.AuditLog.hash, m.AuditLog.created_at)
        .where(m.AuditLog.user_id == user_id).order_by(m.AuditLog.id)
    ).all()
    prev = GENESIS_HASH
    for r in rows:
        expected = _digest(prev, user_id, r.run_id, r.proposal_id, r.actor, r.action, r.detail or {}, r.created_at)
        if r.prev_hash != prev or r.hash != expected:
            return False, r.id
        prev = r.hash
    return True, None


def list_entries(db: Session, user_id: str, run_id: str | None = None) -> list[AuditEntry]:
    query = select(m.AuditLog).where(m.AuditLog.user_id == user_id)
    if run_id:
        query = query.where(m.AuditLog.run_id == run_id)
    rows = db.execute(query.order_by(m.AuditLog.id)).scalars().all()
    return [AuditEntry(id=r.id, run_id=r.run_id, proposal_id=r.proposal_id, actor=r.actor, action=r.action,
                       detail=r.detail or {}, prev_hash=r.prev_hash, hash=r.hash, created_at=r.created_at)
            for r in rows]