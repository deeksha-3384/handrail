"""Undo for one proposal or a whole run. Reversible: delete the created event or draft. Conditional: restore the
old values only if the etag is unchanged, otherwise report undo_conflict and overwrite nothing. Irreversible: never.
No FastAPI here (Step 25 wires routes). Every query is scoped by user_id."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from contracts.schemas import Proposal as ProposalOut, UndoRunItem, UndoRunOut
from integrations.errors import EtagMismatch, NotFoundError

from ..db import models as m
from ..errors import HandrailError
from ..execution.executor import translate_error
from ..gateway.approvals import _load
from ..gateway.service import Publish, _audit, _noop, proposal_out
from ..ids import new_id


def _claim(db: Session, prop: m.Proposal) -> bool:
    """Atomic lock: only one caller can take an executed proposal that is not already being undone."""
    result = db.execute(
        update(m.Proposal)
        .where(m.Proposal.id == prop.id, m.Proposal.user_id == prop.user_id,
               m.Proposal.status == "executed", m.Proposal.lock_token.is_(None))
        .values(lock_token=new_id("lock"))
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        return False
    db.commit()
    db.refresh(prop)
    return True


def _run_inverse(client: Any, user_id: str, rec: m.UndoRecord) -> None:
    tool = rec.inverse_tool
    args = rec.inverse_args or {}
    if tool == "calendar_delete_event":
        client.delete_event(user_id, args["calendar_id"], args["event_id"])
    elif tool == "gmail_delete_draft":
        client.delete_draft(user_id, args["draft_id"])
    elif tool == "calendar_update_event":
        client.update_event(user_id, args["calendar_id"], args["event_id"], args["fields"], rec.version_etag)
    else:
        raise HandrailError(409, "conflict", "This action has no undo")


def undo_proposal(db: Session, user_id: str, proposal_id: str, client: Any, *,
                  publish: Publish = _noop) -> ProposalOut:
    prop = _load(db, user_id, proposal_id)
    if prop.undo_class == "irreversible":
        raise HandrailError(409, "conflict", "Irreversible actions cannot be undone")
    if prop.status != "executed":
        raise HandrailError(409, "conflict", f"Only executed proposals can be undone (status: {prop.status})")
    rec = db.execute(
        select(m.UndoRecord).where(m.UndoRecord.proposal_id == prop.id, m.UndoRecord.user_id == user_id)
        .order_by(m.UndoRecord.created_at.desc()).limit(1)
    ).scalar_one_or_none()
    if rec is None or rec.status != "available":
        raise HandrailError(409, "conflict", "No undo is available for this proposal")
    if not _claim(db, prop):
        raise HandrailError(409, "conflict", "Proposal is already being undone or changed")

    conflict: dict[str, Any] | None = None
    try:
        _run_inverse(client, user_id, rec)
    except EtagMismatch as exc:
        current = exc.current or {}
        conflict = {
            "message": "The event was changed after Handrail updated it; your newer version was not overwritten.",
            "current_etag": exc.current_etag, "expected_etag": exc.expected_etag,
            "current": {k: current.get(k) for k in ("title", "start", "end")} if current else None,
        }
    except NotFoundError:
        if rec.inverse_tool == "calendar_update_event":
            conflict = {"message": "The event no longer exists, so there is nothing to restore."}
        # delete event or delete draft: it is already gone, which is the state undo wanted
    except Exception as exc:
        err = translate_error(exc)
        prop.lock_token = None
        db.commit()
        _audit(db, publish, user_id, "system", "proposal.undo_failed", run_id=prop.run_id, proposal_id=prop.id,
               detail={"tool": prop.tool})
        raise err from exc

    if conflict:
        prop.status = "undo_conflict"
        prop.result = {**(prop.result or {}), "conflict": conflict}
        rec.status = "conflict"
        action = "proposal.undo_conflict"
    else:
        prop.status = "undone"
        rec.status = "done"
        action = "proposal.undone"
    prop.lock_token = None
    _audit(db, publish, user_id, "user", action, run_id=prop.run_id, proposal_id=prop.id,
           detail={"tool": prop.tool, "inverse_tool": rec.inverse_tool})  # commits the changes above
    publish("proposal.updated", proposal_out(prop).model_dump(mode="json"))
    return proposal_out(prop)


def undo_run(db: Session, user_id: str, run_id: str, client: Any, *, publish: Publish = _noop) -> UndoRunOut:
    run = db.get(m.Run, run_id)
    if run is None or run.user_id != user_id:
        raise HandrailError(404, "not_found", "Run not found")
    ids = db.execute(
        select(m.Proposal.id).where(m.Proposal.run_id == run_id, m.Proposal.user_id == user_id,
                                    m.Proposal.status == "executed", m.Proposal.undo_class != "irreversible")
        .order_by(m.Proposal.created_at.desc(), m.Proposal.id.desc())
    ).scalars().all()
    _audit(db, publish, user_id, "user", "run.undo_requested", run_id=run_id, detail={"count": len(ids)})
    results: list[UndoRunItem] = []
    for proposal_id in ids:  # newest first, so later changes are rewound before earlier ones
        try:
            out = undo_proposal(db, user_id, proposal_id, client, publish=publish)
            results.append(UndoRunItem(proposal_id=proposal_id, status=out.status))
        except HandrailError:
            current = db.get(m.Proposal, proposal_id)
            db.refresh(current)
            results.append(UndoRunItem(proposal_id=proposal_id, status=current.status))
    return UndoRunOut(run_id=run_id, results=results)