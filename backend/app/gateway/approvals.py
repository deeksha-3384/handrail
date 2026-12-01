"""Approve, reject and edit proposals. Order for approve: ownership -> pending/expiry -> revalidate (arguments, policy,
rails, kill switch, tool pin) -> atomic claim (the execution lock; the pending->executing switch also gives idempotency)
-> execute -> record inverse -> audit. Every query is scoped by user_id. No FastAPI here (Step 25 wires routes)."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import update
from sqlalchemy.orm import Session

from contracts.schemas import Proposal as ProposalOut

from ..db import models as m
from ..db.models import utcnow
from ..errors import HandrailError
from ..execution.executor import check_args
from ..ids import new_id
from ..policy.engine import PolicyDecision, evaluate
from ..provenance.engine import ResolvedArgument
from ..tools import ToolSpec, get_tool
from .service import Publish, _audit, _execute_allowed, _noop, is_quarantined, load_rails, proposal_out, summarize


def _load(db: Session, user_id: str, proposal_id: str) -> m.Proposal:
    prop = db.get(m.Proposal, proposal_id)
    if prop is None or prop.user_id != user_id:
        raise HandrailError(404, "not_found", "Proposal not found")
    return prop


def _spec(prop: m.Proposal) -> ToolSpec:
    spec = get_tool(prop.tool)
    if spec is None:
        raise HandrailError(400, "invalid_request", f"Unknown tool '{prop.tool}'")
    return spec


def _args(prop: m.Proposal) -> dict[str, Any]:
    return {a.name: a.value for a in prop.arguments}


def _push(publish: Publish, prop: m.Proposal) -> None:
    publish("proposal.updated", proposal_out(prop).model_dump(mode="json"))


def _transition(db: Session, prop: m.Proposal, **values: Any) -> bool:
    """Atomic pending -> something. True only for the one caller that wins; this is the lock."""
    result = db.execute(
        update(m.Proposal)
        .where(m.Proposal.id == prop.id, m.Proposal.user_id == prop.user_id, m.Proposal.status == "pending")
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        return False
    db.commit()
    db.refresh(prop)
    return True


def _require_pending(db: Session, publish: Publish, prop: m.Proposal) -> None:
    if prop.status == "pending" and prop.expires_at < utcnow():
        if _transition(db, prop, status="expired"):
            _audit(db, publish, prop.user_id, "system", "proposal.expired", run_id=prop.run_id, proposal_id=prop.id)
            _push(publish, prop)
        raise HandrailError(409, "conflict", "Proposal has expired")
    if prop.status == "expired":
        raise HandrailError(409, "conflict", "Proposal has expired")
    if prop.status != "pending":
        raise HandrailError(409, "conflict", f"Proposal is not pending (status: {prop.status})")


def _reevaluate(db: Session, user_id: str, spec: ToolSpec, prop: m.Proposal) -> PolicyDecision:
    """Policy on the stored arguments (trust was computed by the backend when they were saved or edited)."""
    resolved = [ResolvedArgument(name=a.name, value=a.value, origin=a.origin, trust=a.trust,
                                 is_sink=a.is_sink, snippet=a.snippet) for a in prop.arguments]
    user = db.get(m.User, user_id)
    return evaluate(spec, resolved, rails=load_rails(db, user_id), tool_quarantined=is_quarantined(db, spec.name),
                    kill_switch=bool(user and user.kill_switch))


def _mark_blocked(db: Session, publish: Publish, prop: m.Proposal, decision: PolicyDecision, action: str) -> None:
    prop.status = "blocked"
    prop.decision = "block"
    prop.rule_id = decision.rule_id
    prop.decision_reason = decision.reason
    prop.decided_at = utcnow()
    prop.decided_via = "policy"
    _audit(db, publish, prop.user_id, "system", action, run_id=prop.run_id, proposal_id=prop.id,
           detail={"rule_id": decision.rule_id})
    _push(publish, prop)


def approve_proposal(db: Session, user_id: str, proposal_id: str, client: Any, *,
                     publish: Publish = _noop) -> ProposalOut:
    prop = _load(db, user_id, proposal_id)
    _require_pending(db, publish, prop)
    spec = _spec(prop)
    run = db.get(m.Run, prop.run_id)
    if run is None or run.user_id != user_id:
        raise HandrailError(404, "not_found", "Run not found")

    args = _args(prop)
    error = check_args(prop.tool, args)
    if error:
        raise HandrailError(400, "invalid_request", error)
    decision = _reevaluate(db, user_id, spec, prop)
    if decision.decision == "block":
        _mark_blocked(db, publish, prop, decision, "proposal.revalidation_blocked")
        raise HandrailError(403, "policy_blocked", decision.reason, {"rule_id": decision.rule_id})

    if not _transition(db, prop, status="executing", lock_token=new_id("lock"), decided_at=utcnow(),
                       decided_via="user"):
        raise HandrailError(409, "conflict", "Proposal was already decided or is being executed")
    _audit(db, publish, user_id, "user", "proposal.approved", run_id=prop.run_id, proposal_id=prop.id)
    try:
        _execute_allowed(db, run, prop, args, client, publish)
    finally:
        prop.lock_token = None
        db.commit()
    return proposal_out(prop)


def reject_proposal(db: Session, user_id: str, proposal_id: str, *, publish: Publish = _noop) -> ProposalOut:
    prop = _load(db, user_id, proposal_id)
    _require_pending(db, publish, prop)
    if not _transition(db, prop, status="rejected", decided_at=utcnow(), decided_via="user"):
        raise HandrailError(409, "conflict", "Proposal was already decided")
    _audit(db, publish, user_id, "user", "proposal.rejected", run_id=prop.run_id, proposal_id=prop.id)
    _push(publish, prop)
    return proposal_out(prop)


def edit_proposal(db: Session, user_id: str, proposal_id: str, edits: dict[str, Any], *,
                  publish: Publish = _noop) -> ProposalOut:
    prop = _load(db, user_id, proposal_id)
    _require_pending(db, publish, prop)
    spec = _spec(prop)
    if not edits:
        raise HandrailError(400, "invalid_request", "No edits given")
    for name in edits:
        if name not in spec.arg_names:
            raise HandrailError(400, "invalid_request", f"Unknown argument '{name}' for tool {prop.tool}")
    args = _args(prop)
    args.update(edits)
    error = check_args(prop.tool, args)
    if error:
        raise HandrailError(400, "invalid_request", error)

    by_name = {a.name: a for a in prop.arguments}
    for name, value in edits.items():
        source_id = new_id("src")
        digest = hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode("utf-8")).hexdigest()
        db.add(m.Source(id=source_id, run_id=prop.run_id, user_id=user_id, type="user_input",
                        label=name[:120], content_hash=digest, trust="trusted"))
        origin = {"type": "user_input", "source_id": source_id, "span": None, "derived_from": []}
        row = by_name.get(name)
        if row is None:
            prop.arguments.append(m.ArgumentRow(user_id=user_id, position=len(prop.arguments), name=name,
                                                value=value, origin=origin, trust="trusted",
                                                is_sink=name in spec.sink_args, snippet=None))
        else:
            row.value = value
            row.origin = origin
            row.trust = "trusted"
            row.snippet = None

    decision = _reevaluate(db, user_id, spec, prop)
    prop.summary = summarize(prop.tool, args)
    if decision.decision == "block":
        _mark_blocked(db, publish, prop, decision, "proposal.edit_blocked")
        return proposal_out(prop)
    if decision.decision == "request_approval":
        prop.decision = "request_approval"
        prop.rule_id = decision.rule_id
        prop.decision_reason = decision.reason
    # If the edited proposal would now be "allow" it still waits for the user's tap, with its original reason.
    _audit(db, publish, user_id, "user", "proposal.edited", run_id=prop.run_id, proposal_id=prop.id,
           detail={"fields": sorted(edits), "decision": decision.decision, "rule_id": decision.rule_id})
    _push(publish, prop)
    return proposal_out(prop)