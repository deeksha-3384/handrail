"""Real gateway logic: runs, source registration, trust, policy, proposals, execution of allowed writes.
No FastAPI here (Step 25 wires it to routes). Every query is scoped by user_id."""
from __future__ import annotations

import hashlib
from datetime import timedelta
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from contracts.schemas import ArgumentOut, Proposal as ProposalOut, RunCreateIn, RunCreateOut, ToolCallIn, ToolCallOut

from ..audit import log as audit
from ..db import models as m
from ..db.models import utcnow
from ..errors import HandrailError
from ..execution.executor import ExecOutcome, as_list, check_args, execute_read, execute_write, translate_error
from ..ids import new_id
from ..policy.engine import PolicyDecision, evaluate
from ..provenance.engine import SourceInfo, SourceRegistry, resolve_arguments
from ..provenance.snippets import BodyCache
from ..tools import ToolSpec, get_tool

APPROVAL_TTL_MINUTES = 30
BODY_CACHE = BodyCache()  # RAM only, short-lived; full bodies never reach the database

Publish = Callable[[str, dict[str, Any]], None]


def _noop(event: str, data: dict[str, Any]) -> None:
    return None


_INITIAL_STATUS = {"allow": "executing", "request_approval": "pending", "block": "blocked"}
_TOOL_STATUS = {"executed": "executed", "pending": "pending_approval", "blocked": "blocked"}


# ---------------------------------------------------------------- helpers
def ensure_user(db: Session, user_id: str, email: str | None = None) -> m.User:
    user = db.get(m.User, user_id)
    if user is None:
        user = m.User(id=user_id, email=email or f"{user_id}@handrail.local")
        db.add(user)
    return user


def load_rails(db: Session, user_id: str) -> list[dict[str, Any]]:
    row = db.execute(
        select(m.Policy).where(m.Policy.user_id == user_id).order_by(m.Policy.updated_at.desc()).limit(1)
    ).scalar_one_or_none()
    return list(row.rules or []) if row else []


def is_quarantined(db: Session, tool: str) -> bool:
    row = db.execute(
        select(m.ToolPin).where(m.ToolPin.tool == tool, m.ToolPin.status == "quarantined").limit(1)
    ).first()
    return row is not None


def build_registry(db: Session, run: m.Run) -> SourceRegistry:
    """Only sources registered for THIS run count. user_input values come from the run's stored user_inputs."""
    registry = SourceRegistry()
    rows = db.execute(
        select(m.Source).where(m.Source.run_id == run.id, m.Source.user_id == run.user_id)
    ).scalars().all()
    for s in rows:
        if s.type == "user_input":
            inputs = run.user_inputs or {}
            if s.trust == "trusted" and s.label in inputs:
                registry.add(SourceInfo(s.id, "user_input", "trusted", value=inputs[s.label], label=s.label))
        elif s.type == "system":
            registry.add(SourceInfo(s.id, "system", "trusted", label=s.label))
        else:
            registry.add(SourceInfo(s.id, s.type, "untrusted", label=s.label))  # type: ignore[arg-type]
    return registry


def _short(value: Any, limit: int = 80) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def summarize(tool: str, args: dict[str, Any]) -> str:
    if tool == "calendar_create_event":
        return (f"Add '{_short(args.get('title', ''))}' on {_short(args.get('start', ''))} "
                f"to calendar '{_short(args.get('calendar_id') or 'primary', 40)}'")
    if tool == "gmail_create_draft":
        return f"Create draft to {_short(', '.join(as_list(args.get('to'))), 60)} with subject '{_short(args.get('subject') or '', 60)}'"
    if tool == "gmail_send_message":
        return f"Send email to {_short(', '.join(as_list(args.get('to'))), 60)} with subject '{_short(args.get('subject') or '', 60)}'"
    if tool == "calendar_update_event":
        changed = sorted(k for k in ("title", "start", "end", "description", "attendees") if args.get(k) is not None)
        return f"Change event {_short(args.get('event_id', ''), 40)}: {', '.join(changed) or 'no fields'}"
    if tool == "calendar_delete_event":
        return f"Delete event {_short(args.get('event_id', ''), 40)}"
    return f"{tool}"


def proposal_out(p: m.Proposal) -> ProposalOut:
    return ProposalOut(
        id=p.id, run_id=p.run_id, user_id=p.user_id, tool=p.tool, tier=p.tier, summary=p.summary,
        arguments=[ArgumentOut(name=a.name, value=a.value, origin=a.origin, trust=a.trust,
                               is_sink=a.is_sink, snippet=a.snippet) for a in p.arguments],
        decision=p.decision, decision_reason=p.decision_reason, rule_id=p.rule_id, status=p.status,
        undo_class=p.undo_class, idempotency_key=p.idempotency_key, expires_at=p.expires_at,
        created_at=p.created_at, decided_at=p.decided_at, result=p.result)


def _audit(db: Session, publish: Publish, user_id: str, actor: str, action: str, *, run_id: str | None = None,
           proposal_id: str | None = None, detail: dict[str, Any] | None = None) -> None:
    entry = audit.append(db, user_id, actor, action, run_id=run_id, proposal_id=proposal_id, detail=detail)
    publish("audit.appended", {"id": entry.id, "run_id": entry.run_id, "actor": entry.actor,
                               "action": entry.action, "hash": entry.hash})


def _undo_record(prop: m.Proposal, outcome: ExecOutcome) -> m.UndoRecord:
    return m.UndoRecord(
        id=new_id("undo"), proposal_id=prop.id, user_id=prop.user_id, undo_class=outcome.undo_class,
        inverse_tool=outcome.inverse_tool, inverse_args=outcome.inverse_args, version_etag=outcome.version_etag,
        snapshot=outcome.snapshot, status="unavailable" if outcome.undo_class == "irreversible" else "available")


# ---------------------------------------------------------------- runs
def create_run(db: Session, user_id: str, body: RunCreateIn, *, publish: Publish = _noop,
               email: str | None = None) -> RunCreateOut:
    ensure_user(db, user_id, email)
    run_id = new_id("run")
    db.add(m.Run(id=run_id, user_id=user_id, mode=body.mode, trigger=body.trigger, user_goal=body.user_goal,
                 user_inputs=dict(body.user_inputs), status="running", attack_id=body.attack_id,
                 case_id=body.case_id))
    sources: dict[str, str] = {}
    for name in body.user_inputs:
        source_id = new_id("src")
        sources[name] = source_id
        db.add(m.Source(id=source_id, run_id=run_id, user_id=user_id, type="user_input",
                        label=name[:120], trust="trusted"))
    _audit(db, publish, user_id, "system", "run.created", run_id=run_id,
           detail={"mode": body.mode, "trigger": body.trigger})
    publish("run.updated", {"run_id": run_id, "status": "running", "mode": body.mode})
    return RunCreateOut(run_id=run_id, user_input_sources=sources)


# ---------------------------------------------------------------- the gateway call
def _argument_map(spec: ToolSpec, body: ToolCallIn) -> dict[str, Any]:
    args: dict[str, Any] = {}
    for a in body.arguments:
        if a.name not in spec.arg_names:
            raise HandrailError(400, "invalid_request", f"Unknown argument '{a.name}' for tool {spec.name}")
        if a.name in args:
            raise HandrailError(400, "invalid_request", f"Duplicate argument '{a.name}'")
        args[a.name] = a.value
    return args


_FORCED_RULE = {"allow": "R-DATA-TAINTED", "request_approval": "R-SINK-UNKNOWN", "block": "R-SINK-TAINTED-SEND"}


def call_tool(db: Session, user_id: str, body: ToolCallIn, client: Any, *, bodies: BodyCache = BODY_CACHE,
            publish: Publish = _noop, force_decision: str | None = None) -> tuple[ToolCallOut, int]:
    """Returns (response body, HTTP status). Raises HandrailError for invalid calls."""
    run = db.get(m.Run, body.run_id)
    if run is None or run.user_id != user_id:
        raise HandrailError(404, "not_found", "Run not found")
    if run.status != "running":
        raise HandrailError(
            409, "conflict", "Run is not active"
        )

    if run.mode != "handrail":
        raise HandrailError(400, "invalid_request", "This is a baseline run; use /baseline/tools/call")
    spec = get_tool(body.tool)
    if spec is None:
        raise HandrailError(400, "invalid_request", f"Unknown tool '{body.tool}'")
    args = _argument_map(spec, body)

    registry = build_registry(db, run)
    resolved = resolve_arguments(spec, body.arguments, registry, bodies)
    user = db.get(m.User, user_id)
    decision = evaluate(spec, resolved, rails=load_rails(db, user_id), tool_quarantined=is_quarantined(db, spec.name),
                        kill_switch=bool(user and user.kill_switch))
    
    if force_decision is not None and spec.tier != "t0":  # MOCK_MODE test helper only; the route guards it
        if force_decision not in _FORCED_RULE:
            raise HandrailError(400, "invalid_request", "mock_decision must be allow, request_approval or block")
        decision = PolicyDecision(force_decision, _FORCED_RULE[force_decision],
                                  f"[MOCK] Forced decision '{force_decision}' for testing; the real policy was bypassed.")

    if spec.tier == "t0":
        return _run_read(db, run, spec, args, decision, client, bodies, publish)
    return _run_write(db, run, spec, args, resolved, decision, client, publish)


def _run_read(db, run, spec, args, decision, client, bodies, publish) -> tuple[ToolCallOut, int]:
    if decision.decision != "allow":
        _audit(db, publish, run.user_id, "system", "tool.read_blocked", run_id=run.id,
               detail={"tool": spec.name, "rule_id": decision.rule_id})
        return ToolCallOut(status="blocked", decision="block", rule_id=decision.rule_id, reason=decision.reason), 200
    error = check_args(spec.name, args)
    if error:
        raise HandrailError(400, "invalid_request", error)
    try:
        outcome = execute_read(client, run.user_id, spec.name, args)
    except Exception as exc:
        raise translate_error(exc) from exc
    source_id = new_id("src")
    db.add(m.Source(
        id=source_id, run_id=run.id, user_id=run.user_id, type=outcome.source_type, external_id=outcome.external_id,
        content_hash=hashlib.sha256(outcome.content.encode("utf-8")).hexdigest(),
        sender=(outcome.sender or None) and outcome.sender[:320], label=outcome.label[:120], trust="untrusted"))
    if outcome.body is not None:
        bodies.put(source_id, outcome.body)
    _audit(db, publish, run.user_id, "agent", "tool.read", run_id=run.id,
           detail={"tool": spec.name, "source_id": source_id})
    return ToolCallOut(status="executed", decision="allow", rule_id=decision.rule_id, proposal_id=None,
                       result={"source_id": source_id, **outcome.payload}, reason=decision.reason), 200


def _run_write(db, run, spec, args, resolved, decision, client, publish) -> tuple[ToolCallOut, int]:
    if decision.decision != "block":
        error = check_args(spec.name, args)
        if error:
            raise HandrailError(400, "invalid_request", error)
    created = utcnow()
    prop = m.Proposal(
        id=new_id("prop"), run_id=run.id, user_id=run.user_id, tool=spec.name, tier=spec.tier,
        summary=summarize(spec.name, args), decision=decision.decision, decision_reason=decision.reason,
        rule_id=decision.rule_id, status=_INITIAL_STATUS[decision.decision], undo_class=spec.undo_class,
        idempotency_key=new_id("idem"), expires_at=created + timedelta(minutes=APPROVAL_TTL_MINUTES),
        created_at=created, decided_at=None if decision.decision == "request_approval" else created,
        decided_via=None if decision.decision == "request_approval" else "policy")
    for i, r in enumerate(resolved):
        prop.arguments.append(m.ArgumentRow(user_id=run.user_id, position=i, name=r.name, value=r.value,
                                            origin=r.origin, trust=r.trust, is_sink=r.is_sink, snippet=r.snippet))
    db.add(prop)
    # Saved (committed) before anything executes, so a crash cannot lose the proposal.
    _audit(db, publish, run.user_id, "agent", "proposal.created", run_id=run.id, proposal_id=prop.id,
           detail={"tool": spec.name, "decision": decision.decision, "rule_id": decision.rule_id})
    publish("proposal.created", proposal_out(prop).model_dump(mode="json"))

    if decision.decision == "block":
        _audit(db, publish, run.user_id, "system", "proposal.blocked", run_id=run.id, proposal_id=prop.id,
               detail={"rule_id": decision.rule_id})
    elif decision.decision == "allow":
        _execute_allowed(db, run, prop, args, client, publish)

    out = ToolCallOut(status=_TOOL_STATUS[prop.status], decision=decision.decision, rule_id=decision.rule_id,
                      proposal_id=prop.id, result=prop.result, reason=decision.reason)
    return out, 202 if prop.status == "pending" else 200


def _execute_allowed(db, run, prop, args, client, publish) -> None:
    try:
        outcome = execute_write(client, run.user_id, prop.tool, args)
    except Exception as exc:
        err = translate_error(exc)
        prop.status = "failed"
        prop.result = {"error": err.message}
        _audit(db, publish, run.user_id, "system", "proposal.failed", run_id=run.id, proposal_id=prop.id,
               detail={"tool": prop.tool})
        publish("proposal.updated", proposal_out(prop).model_dump(mode="json"))
        raise err from exc
    prop.status = "executed"
    prop.executed_at = utcnow()
    prop.result = outcome.result
    db.add(_undo_record(prop, outcome))
    _audit(db, publish, run.user_id, "system", "proposal.executed", run_id=run.id, proposal_id=prop.id,
           detail={"tool": prop.tool})
    publish("proposal.updated", proposal_out(prop).model_dump(mode="json"))

# --------------------------------------------------------- run lifecycle

def finish_run(
    db: Session,
    user_id: str,
    run_id: str,
    status: str,
    *,
    publish: Publish = _noop,
):
    """Finish a run once, without duplicating audit records."""

    from sqlalchemy import update
    from contracts.schemas import RunFinishOut

    if status not in ("completed", "failed"):
        raise HandrailError(
            400, "invalid_request", "Invalid terminal status"
        )

    run = db.get(m.Run, run_id)

    if run is None or run.user_id != user_id:
        raise HandrailError(
            404, "not_found", "Run not found"
        )

    finished_at = utcnow()

    changed = db.execute(
        update(m.Run)
        .where(
            m.Run.id == run_id,
            m.Run.user_id == user_id,
            m.Run.status == "running",
        )
        .values(
            status=status,
            finished_at=finished_at,
        )
        .execution_options(synchronize_session=False)
    ).rowcount

    if changed != 1:
        db.refresh(run)

        if run.status == status and run.finished_at is not None:
            return RunFinishOut(
                run_id=run.id,
                status=run.status,
                finished_at=run.finished_at,
            )

        raise HandrailError(
            409,
            "conflict",
            "Run already has a different terminal status",
        )

    _audit(
        db,
        publish,
        user_id,
        "agent",
        "run.finished",
        run_id=run_id,
        detail={"status": status},
    )

    db.refresh(run)

    publish(
        "run.updated",
        {
            "run_id": run.id,
            "status": run.status,
            "mode": run.mode,
            "finished_at": run.finished_at.isoformat(),
        },
    )

    return RunFinishOut(
        run_id=run.id,
        status=run.status,
        finished_at=run.finished_at,
    )
