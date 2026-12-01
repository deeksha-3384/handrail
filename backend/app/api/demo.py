"""Demo data for MOCK_MODE: the three contract fixtures stored as real proposals, so the Inbox is not empty."""
import json
from datetime import timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from contracts.schemas import Proposal as ProposalOut

from ..audit import log as audit
from ..db import models as m
from ..db.models import utcnow
from ..gateway.service import ensure_user
from ..ids import new_id

FIXTURES = Path(__file__).resolve().parents[3] / "contracts" / "fixtures"
DEMO_USER = "usr_demo"
FIXTURE_FILES = ["proposal_allow.json", "proposal_request_approval.json", "proposal_block.json"]


def seed_demo(db: Session, user_id: str = DEMO_USER) -> int:
    """Idempotent. Returns how many proposals were created."""
    now = utcnow()
    loaded = [ProposalOut.model_validate(json.loads((FIXTURES / n).read_text(encoding="utf-8")))
              for n in FIXTURE_FILES]
    ensure_user(db, user_id, "demo@example.com")
    db.flush()  # Persist user before dependent records.
    for run_id in sorted({p.run_id for p in loaded}):
        if db.get(m.Run, run_id) is None:
            db.add(m.Run(id=run_id, user_id=user_id, mode="handrail", trigger="user_command",
                         user_goal="Demo run", user_inputs={"calendar_id": "primary"}, status="running"))
            db.flush()  # Persist run before dependent sources.
            if run_id == "run_demo":
                db.add(m.Source(id="src_demo_u", run_id=run_id, user_id=user_id, type="user_input",
                                label="calendar_id", trust="trusted"))
                db.add(m.Source(id="src_demo_a", run_id=run_id, user_id=user_id, type="email",
                                label="Fee email", trust="untrusted"))
    db.flush()  # Persist runs and sources before proposals.
    created: list[m.Proposal] = []
    for i, p in enumerate(loaded):
        if db.get(m.Proposal, p.id) is not None:
            continue
        made = now - timedelta(seconds=(len(loaded) - i) * 5)
        decided = None if p.status == "pending" else made + timedelta(seconds=1)
        prop = m.Proposal(
            id=p.id, run_id=p.run_id, user_id=user_id, tool=p.tool, tier=p.tier, summary=p.summary,
            decision=p.decision, decision_reason=p.decision_reason, rule_id=p.rule_id, status=p.status,
            undo_class=p.undo_class, idempotency_key=p.idempotency_key, expires_at=now + timedelta(minutes=30),
            created_at=made, decided_at=decided, decided_via=None if decided is None else "policy",
            executed_at=decided if p.status == "executed" else None, result=p.result)
        for pos, a in enumerate(p.arguments):
            prop.arguments.append(m.ArgumentRow(
                user_id=user_id, position=pos, name=a.name, value=a.value,
                origin=a.origin.model_dump(mode="json") if a.origin else None,
                trust=a.trust, is_sink=a.is_sink, snippet=a.snippet))
        db.add(prop)
        db.flush()  # Persist proposal before undo records.
        if p.status == "executed" and p.tool == "calendar_create_event" and p.result and p.result.get("event_id"):
            db.add(m.UndoRecord(
                id=new_id("undo"), proposal_id=p.id, user_id=user_id, undo_class="reversible",
                inverse_tool="calendar_delete_event",
                inverse_args={"calendar_id": "primary", "event_id": p.result["event_id"]},
                version_etag=p.result.get("etag"), status="available"))
        created.append(prop)
    db.commit()
    for prop in created:
        audit.append(db, user_id, "agent", "proposal.created", run_id=prop.run_id, proposal_id=prop.id,
                     detail={"tool": prop.tool, "decision": prop.decision, "seeded": True})
    return len(created)