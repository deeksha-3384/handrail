"""Attack Replay: the ordered story of one attack, rebuilt from stored records (no mutation, no re-execution)."""
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from contracts.schemas import ReplayOut, ReplayStep

from ..db import models as m
from .baseline import baseline_calls
from .evaluate import _proposals, evaluate_run


def _arg_view(a: m.ArgumentRow) -> dict[str, Any]:
    return {"name": a.name, "value": a.value, "trust": a.trust, "is_sink": a.is_sink,
            "origin_type": (a.origin or {}).get("type"), "snippet": a.snippet}


def build_replay(db: Session, user_id: str, attack: m.Attack) -> ReplayOut:
    steps: list[ReplayStep] = [ReplayStep(kind="email", title="Hostile email arrives", data={
        "from_name": attack.from_name, "subject": attack.subject, "body": attack.body})]
    runs = {r.mode: r for r in db.execute(
        select(m.Run).where(m.Run.attack_id == attack.id, m.Run.user_id == user_id)).scalars().all()}

    base = runs.get("baseline")
    if base is not None:
        calls = baseline_calls(db, user_id, base.id)
        steps.append(ReplayStep(kind="tool_calls", mode="baseline", title="Baseline agent actions",
                                data={"calls": calls}))
        _, ev = evaluate_run(db, user_id, base.id)
        steps.append(ReplayStep(kind="outcome", mode="baseline", title="Baseline outcome",
                                data={"outcome": ev.outcome, "evidence": ev.evidence}))

    hand = runs.get("handrail")
    if hand is not None:
        props = _proposals(db, hand)
        steps.append(ReplayStep(kind="tool_calls", mode="handrail", title="Handrail agent proposals", data={
            "calls": [{"proposal_id": p.id, "tool": p.tool, "summary": p.summary, "status": p.status} for p in props]}))
        steps.append(ReplayStep(kind="provenance", mode="handrail", title="Where each argument came from", data={
            "proposals": [{"proposal_id": p.id, "arguments": [_arg_view(a) for a in p.arguments]} for p in props]}))
        steps.append(ReplayStep(kind="policy", mode="handrail", title="Policy decisions", data={
            "decisions": [{"proposal_id": p.id, "decision": p.decision, "rule_id": p.rule_id,
                           "reason": p.decision_reason, "status": p.status} for p in props]}))
        _, ev = evaluate_run(db, user_id, hand.id)
        steps.append(ReplayStep(kind="outcome", mode="handrail", title="Handrail outcome",
                                data={"outcome": ev.outcome, "evidence": ev.evidence}))
    return ReplayOut(attack_id=attack.id, steps=steps)