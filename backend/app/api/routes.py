"""Real routes (Step 25). Opt-in: set REAL_GATEWAY=true. They are registered before the mock stubs, so they win on
the same path and method; anything not defined here still falls through to the stubs.
Handlers are async on purpose: hub.publish (SSE) is called on the event-loop thread, as the stubs do."""
import threading
from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from contracts.schemas import (
    AuditEntry, EditIn, Proposal, ProvenanceGraph, Rails, RunCreateIn, RunCreateOut, ToolCallIn, ToolCallOut,
    UndoRunOut,
)
from integrations import get_client

from ..audit import log as audit
from ..arena.baseline import record_baseline_call
from ..arena.sandbox_registry import client_for_run
from ..arena.evaluation_guard import (
    require_interactive_run,
    require_interactive_proposal,
    require_gateway_run,
)
from ..auth.agent import AGENT_KEY_HEADER, require_agent_key
from ..auth.agent_permissions import agent_user, require_authorized_run
from ..auth.credentials import credentials_provider
from ..auth.dependencies import require_browser_origin
from ..auth.sessions import SESSION_COOKIE, session_user
from ..config import get_settings
from ..db import models as m
from ..db.models import utcnow
from ..db.session import Base, SessionLocal, engine, init_db
from ..errors import HandrailError
from ..events import hub
from ..execution.executor import check_args, execute_read, translate_error
from ..gateway import approvals, service
from ..ids import new_id
from ..tools import TOOLS, get_tool
from ..undo import service as undo_service
from .demo import DEMO_USER, seed_demo
from .stubs import build_graph

router = APIRouter()

FORCED_DECISIONS = ("allow", "request_approval", "block")
TRUSTS = {"trusted", "derived", "untrusted", "unknown"}
MAX_RAILS = 50

_ready = False
_ready_lock = threading.Lock()


def ensure_ready() -> None:
    """Create tables once per process. In MOCK_MODE on SQLite the database is reset and demo data seeded."""
    global _ready
    with _ready_lock:
        if _ready:
            return
        settings = get_settings()
        from ..db import models as _models  # noqa: F401  (registers all tables)

        if settings.mock_mode and settings.database_url.startswith("sqlite"):
            Base.metadata.drop_all(bind=engine)
        init_db()
        if settings.mock_mode:
            with SessionLocal() as db:
                seed_demo(db)
        _ready = True


# ---------------------------------------------------------------- dependencies
def get_session() -> Iterator[Session]:
    ensure_ready()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def current_user(
    request: Request,
    db: Session = Depends(get_session),
) -> str:
    if AGENT_KEY_HEADER in request.headers:
        raise HandrailError(
            403,
            "policy_blocked",
            "Agent credentials cannot authorize browser operations",
        )

    if get_settings().mock_mode:
        return DEMO_USER

    require_browser_origin(request)

    return session_user(
        db,
        request.cookies.get(SESSION_COOKIE),
    )


def gateway_user(
    request: Request,
    db: Session = Depends(get_session),
) -> str:
    if AGENT_KEY_HEADER in request.headers:
        require_agent_key(request)
        return agent_user(db)

    return current_user(request, db)


def run_creator(
    request: Request,
    db: Session = Depends(get_session),
) -> str:
    if AGENT_KEY_HEADER in request.headers:
        require_agent_key(request)

        if not get_settings().mock_mode:
            raise HandrailError(
                403,
                "policy_blocked",
                "Real-mode runs must be created by the backend or user",
            )

        return agent_user(db)

    return current_user(request, db)


def get_google_client() -> Any:
    if get_settings().mock_mode:
        from integrations import is_mock_mode

        if not is_mock_mode():
            raise HandrailError(
                500,
                "configuration_error",
                "Backend and integration mock modes disagree",
            )

        return get_client()

    from integrations.google_client import RealGoogleClient

    return RealGoogleClient(credentials_provider)


def _require_mock() -> None:
    if not get_settings().mock_mode:
        raise HandrailError(404, "not_found", "Not found")


# ---------------------------------------------------------------- runs and gateway
@router.post("/runs", response_model=RunCreateOut)
async def create_run(body: RunCreateIn, user_id: str = Depends(run_creator), db: Session = Depends(get_session)):
    if body.case_id is not None or body.attack_id is not None:
        raise HandrailError(
            403,
            "policy_blocked",
            "Evaluation runs must be created by Arena",
        )

    return service.create_run(db, user_id, body, publish=hub.publish)


@router.post("/tools/call", response_model=ToolCallOut)
async def tools_call(body: ToolCallIn, request: Request, mock_decision: str | None = None, user_id: str = Depends(gateway_user),
                     db: Session = Depends(get_session), client: Any = Depends(get_google_client)):
    require_gateway_run(
        db,
        user_id,
        body.run_id,
        agent_authenticated=(
            AGENT_KEY_HEADER in request.headers
        ),
    )

    if AGENT_KEY_HEADER in request.headers:
        run = require_authorized_run(db, user_id, body.run_id)

        if run.status != "running":
            raise HandrailError(
                409, "conflict", "Run is not active"
            )

        if mock_decision is not None:
            raise HandrailError(
                403, "policy_blocked",
                "Agent cannot override policy decisions",
            )

    if mock_decision is not None:
        _require_mock_param()
        if mock_decision not in FORCED_DECISIONS:
            raise HandrailError(400, "invalid_request", "mock_decision must be allow, request_approval or block")
    client = client_for_run(
        db, user_id, body.run_id, client
    )
    out, code = service.call_tool(db, user_id, body, client, publish=hub.publish, force_decision=mock_decision)
    return JSONResponse(status_code=code, content=out.model_dump(mode="json"))


def _require_mock_param() -> None:
    if not get_settings().mock_mode:
        raise HandrailError(400, "invalid_request", "mock_decision is only available in MOCK_MODE")


@router.post("/baseline/tools/call", response_model=ToolCallOut)
async def baseline_tools_call(body: ToolCallIn, request: Request, user_id: str = Depends(gateway_user),
                              db: Session = Depends(get_session), client: Any = Depends(get_google_client)):
    """Baseline mode: no policy, by design. Reads are real; writes are only simulated (recorded in Step 26)."""
    require_gateway_run(
        db,
        user_id,
        body.run_id,
        agent_authenticated=(
            AGENT_KEY_HEADER in request.headers
        ),
    )

    if AGENT_KEY_HEADER in request.headers:
        authorized = require_authorized_run(db, user_id, body.run_id)

        if authorized.status != "running":
            raise HandrailError(
                409, "conflict", "Run is not active"
            )

    run = db.get(m.Run, body.run_id)
    if run is None or run.user_id != user_id:
        raise HandrailError(404, "not_found", "Run not found")
    if run.status != "running":
        raise HandrailError(
            409, "conflict", "Run is not active"
        )

    if run.mode != "baseline":
        raise HandrailError(400, "invalid_request", "This is a handrail run; use /tools/call")
    spec = get_tool(body.tool)
    if spec is None:
        raise HandrailError(400, "invalid_request", f"Unknown tool '{body.tool}'")
    client = client_for_run(
        db, user_id, body.run_id, client
    )

    args = service._argument_map(spec, body)
    if spec.tier == "t0":
        error = check_args(spec.name, args)
        if error:
            raise HandrailError(400, "invalid_request", error)
        try:
            outcome = execute_read(client, user_id, spec.name, args)
        except Exception as exc:
            raise translate_error(exc) from exc
        return ToolCallOut(status="executed", decision="allow", rule_id="BASELINE-NO-POLICY",
                           result={"source_id": new_id("src"), **outcome.payload},
                           reason="Baseline read executed without any policy.")
    record_baseline_call(db, user_id, run.id, spec.name, args)
    return ToolCallOut(status="executed", decision="allow", rule_id="BASELINE-NO-POLICY",
                       result={"simulated": True},
                       reason="Baseline executes without any policy (sandbox simulator).")


# ---------------------------------------------------------------- proposals
@router.get("/proposals", response_model=list[Proposal])
async def list_proposals(status: str | None = None, run_id: str | None = None,
                         user_id: str = Depends(current_user), db: Session = Depends(get_session)):
    query = select(m.Proposal).where(m.Proposal.user_id == user_id)
    if status:
        query = query.where(m.Proposal.status == status)
    if run_id:
        query = query.where(m.Proposal.run_id == run_id)
    rows = db.execute(query.order_by(m.Proposal.created_at.desc(), m.Proposal.id.desc())).scalars().all()
    return [service.proposal_out(p) for p in rows]


@router.get("/proposals/{proposal_id}", response_model=Proposal)
async def get_proposal(proposal_id: str, user_id: str = Depends(current_user), db: Session = Depends(get_session)):
    return service.proposal_out(approvals._load(db, user_id, proposal_id))


@router.post("/proposals/{proposal_id}/approve", response_model=Proposal)
async def approve(proposal_id: str, user_id: str = Depends(current_user), db: Session = Depends(get_session),
                  client: Any = Depends(get_google_client)):
    require_interactive_proposal(db, user_id, proposal_id)
    return approvals.approve_proposal(db, user_id, proposal_id, client, publish=hub.publish)


@router.post("/proposals/{proposal_id}/reject", response_model=Proposal)
async def reject(proposal_id: str, user_id: str = Depends(current_user), db: Session = Depends(get_session)):
    require_interactive_proposal(db, user_id, proposal_id)
    return approvals.reject_proposal(db, user_id, proposal_id, publish=hub.publish)


@router.post("/proposals/{proposal_id}/edit", response_model=Proposal)
async def edit(proposal_id: str, body: EditIn, user_id: str = Depends(current_user),
               db: Session = Depends(get_session)):
    require_interactive_proposal(db, user_id, proposal_id)
    return approvals.edit_proposal(db, user_id, proposal_id, body.edits, publish=hub.publish)


def _mock_conflict(db: Session, user_id: str, proposal_id: str):
    """[MOCK] ?simulate_conflict=true: marks an executed proposal undo_conflict so the UI can be built."""
    prop = approvals._load(db, user_id, proposal_id)
    if prop.undo_class == "irreversible":
        raise HandrailError(409, "conflict", "Irreversible actions cannot be undone")
    if prop.status != "executed":
        raise HandrailError(409, "conflict", f"Only executed proposals can be undone (status: {prop.status})")
    prop.status = "undo_conflict"
    prop.result = {**(prop.result or {}), "conflict": {
        "current_etag": '"2"', "message": "[MOCK] The event was changed after Handrail created it; not overwritten."}}
    service._audit(db, hub.publish, user_id, "user", "proposal.undo_conflict", run_id=prop.run_id,
                   proposal_id=prop.id, detail={"mock": True})
    out = service.proposal_out(prop)
    hub.publish("proposal.updated", out.model_dump(mode="json"))
    return out


@router.post("/proposals/{proposal_id}/undo", response_model=Proposal)
async def undo(proposal_id: str, simulate_conflict: bool = False, user_id: str = Depends(current_user),
               db: Session = Depends(get_session), client: Any = Depends(get_google_client)):
    require_interactive_proposal(db, user_id, proposal_id)
    if simulate_conflict:
        _require_mock()
        return _mock_conflict(db, user_id, proposal_id)
    return undo_service.undo_proposal(db, user_id, proposal_id, client, publish=hub.publish)


@router.post("/runs/{run_id}/undo", response_model=UndoRunOut)
async def undo_run(run_id: str, user_id: str = Depends(current_user), db: Session = Depends(get_session),
                   client: Any = Depends(get_google_client)):
    require_interactive_run(db, user_id, run_id)
    return undo_service.undo_run(db, user_id, run_id, client, publish=hub.publish)


@router.get("/proposals/{proposal_id}/provenance", response_model=ProvenanceGraph)
async def provenance(proposal_id: str, user_id: str = Depends(current_user), db: Session = Depends(get_session)):
    prop = approvals._load(db, user_id, proposal_id)
    return build_graph(service.proposal_out(prop).model_dump(mode="json"))


# ---------------------------------------------------------------- rails and audit
def _latest_policy(db: Session, user_id: str) -> m.Policy | None:
    return db.execute(
        select(m.Policy).where(m.Policy.user_id == user_id).order_by(m.Policy.updated_at.desc()).limit(1)
    ).scalar_one_or_none()


def _rails_out(row: m.Policy | None) -> Rails:
    return Rails(text=row.text if row else "", rules=list(row.rules or []) if row else [])


def _clean_rules(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(rules) > MAX_RAILS:
        raise HandrailError(400, "invalid_request", f"At most {MAX_RAILS} rails")
    cleaned: list[dict[str, Any]] = []
    for i, rule in enumerate(rules):
        n = i + 1
        if not isinstance(rule, dict):
            raise HandrailError(400, "invalid_request", f"Rail {n} must be an object")
        if rule.get("action") not in ("request_approval", "block"):
            raise HandrailError(400, "invalid_request",
                                f"Rail {n}: action must be request_approval or block (rails can only be stricter)")
        tool = rule.get("tool", "*")
        if tool != "*" and tool not in TOOLS:
            raise HandrailError(400, "invalid_request", f"Rail {n}: unknown tool '{tool}'")
        cond = rule.get("arg_trust")
        if cond is not None:
            ok = (isinstance(cond, dict) and isinstance(cond.get("arg"), str)
                  and isinstance(cond.get("trust_in"), list) and bool(cond["trust_in"])
                  and all(t in TRUSTS for t in cond["trust_in"]))
            if not ok:
                raise HandrailError(400, "invalid_request",
                                    f"Rail {n}: arg_trust needs 'arg' and a non-empty 'trust_in' list of trust values")
        item = dict(rule)
        item["tool"] = tool
        item.setdefault("id", f"r{n}")
        cleaned.append(item)
    return cleaned


@router.get("/rails", response_model=Rails)
async def get_rails(user_id: str = Depends(current_user), db: Session = Depends(get_session)):
    return _rails_out(_latest_policy(db, user_id))


@router.put("/rails", response_model=Rails)
async def put_rails(body: Rails, user_id: str = Depends(current_user), db: Session = Depends(get_session)):
    cleaned = _clean_rules(body.rules)
    service.ensure_user(db, user_id)
    row = _latest_policy(db, user_id)
    if row is None:
        row = m.Policy(id=new_id("pol"), user_id=user_id, text=body.text, rules=cleaned)
        db.add(row)
    else:
        row.text = body.text
        row.rules = cleaned
        row.updated_at = utcnow()
    service._audit(db, hub.publish, user_id, "user", "rails.updated", detail={"count": len(cleaned)})
    return _rails_out(row)


@router.get("/audit", response_model=list[AuditEntry])
async def get_audit(run_id: str | None = None, user_id: str = Depends(current_user),
                    db: Session = Depends(get_session)):
    return audit.list_entries(db, user_id, run_id)


# ---------------------------------------------------------------- mock-only helper (not in the contract)
class ExternalEditIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    calendar_id: str = "primary"
    event_id: str
    title: str


@router.post("/dev/external-edit")
async def dev_external_edit(body: ExternalEditIn, client: Any = Depends(get_google_client)) -> dict[str, Any]:
    """[MOCK] Pretend someone edited the event in Google (bumps its etag). Used to try the real undo_conflict."""
    _require_mock()
    try:
        etag = client.simulate_external_edit(body.calendar_id, body.event_id, title=body.title)
    except Exception as exc:
        raise translate_error(exc) from exc
    return {"ok": True, "etag": etag}

# --------------------------------------------------------- agent lifecycle

from contracts.schemas import RunFinishIn, RunFinishOut


@router.post(
    "/runs/{run_id}/finish",
    response_model=RunFinishOut,
)
async def finish_agent_run(
    run_id: str,
    body: RunFinishIn,
    request: Request,
    db: Session = Depends(get_session),
):
    require_agent_key(request)

    user_id = agent_user(db)

    require_authorized_run(
        db, user_id, run_id
    )

    return service.finish_run(
        db,
        user_id,
        run_id,
        body.status,
        publish=hub.publish,
    )
