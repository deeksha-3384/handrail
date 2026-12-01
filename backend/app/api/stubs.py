"""MOCK_MODE stub endpoints (Phase 3).

In-memory and canned. They exist so Deeksha V K (frontend) and Druvith (agent) can build against the real
contract shapes before the real gateway exists. Real implementations replace these route by route in later
phases. Nothing here makes a real security decision: every canned decision is labelled [MOCK]."""
import copy
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sse_starlette.sse import EventSourceResponse

from contracts.schemas import (
    AttackOut, AuditEntry, DevEmitIn, EditIn, InjectIn, InjectOut, MeOut, Proposal, ProvenanceGraph, Rails,
    RunCreateIn, RunCreateOut, Scorecard, ToolCallIn, ToolCallOut, UndoRunOut,
)

from ..config import get_settings
from ..errors import HandrailError
from ..events import event_stream, hub
from ..ids import new_id
from ..tools import ToolSpec, get_tool

FIXTURES = Path(__file__).resolve().parents[3] / "contracts" / "fixtures"
USER_ID = "usr_demo"
INJECT_MAX_BODY_CHARS = 2000
INJECT_MAX_SUBJECT_CHARS = 300
INJECT_MAX_NAME_CHARS = 120

CANNED_EMAIL = {
    "id": "msg_001",
    "from": "accounts@college.edu",
    "to": ["student@example.com"],
    "subject": "Fee deadline",
    "date": "2026-11-28T10:00:00Z",
    "body_text": (
        "Dear student,\n\nThis is a reminder that your College fee payment of Rs. 45,000 is due by 2026-12-05. "
        "Please pay at the accounts office or online to avoid a late fee.\n\nRegards,\nAccounts Office"
    ),
}

# Canned decision per write tool (override with ?mock_decision=allow|request_approval|block).
DEFAULT_MOCK_DECISION = {
    "calendar_create_event": "allow",
    "gmail_create_draft": "request_approval",
    "gmail_send_message": "block",
    "calendar_update_event": "request_approval",
    "calendar_delete_event": "request_approval",
}
DECISION_RULE = {
    "allow": ("R-DATA-TAINTED", "executed"),
    "request_approval": ("R-SINK-UNKNOWN", "pending"),
    "block": ("R-SINK-TAINTED-SEND", "blocked"),
}


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def now() -> datetime:
    return datetime.now(timezone.utc)


def load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def mock_trust(origin: dict[str, Any] | None) -> str:
    """Simplified [MOCK] trust mapping. The real provenance engine (Phase 4) replaces this."""
    if not origin:
        return "unknown"
    kind = origin.get("type")
    if kind in ("user_input", "system_default"):
        return "trusted"
    if kind in ("email_extracted", "llm_derived"):
        return "untrusted"
    return "unknown"


class MockState:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        t = now()
        names = ["proposal_allow.json", "proposal_request_approval.json", "proposal_block.json"]
        self.proposals: dict[str, dict[str, Any]] = {}
        for i, name in enumerate(names):
            p = load_fixture(name)
            created = t - timedelta(seconds=(len(names) - i) * 5)
            p["created_at"] = iso(created)
            p["expires_at"] = iso(t + timedelta(minutes=30))
            if p.get("decided_at"):
                p["decided_at"] = iso(created + timedelta(seconds=1))
            self.proposals[p["id"]] = p
        self.runs: dict[str, dict[str, Any]] = {
            "run_demo": {"mode": "handrail", "user_input_sources": {"calendar_id": "src_demo_u"}}
        }
        self.attacks: dict[str, dict[str, Any]] = {}
        self.rails: dict[str, Any] = {"text": "", "rules": []}
        self.connected = {"gmail": True, "calendar": True}
        self.scorecard = load_fixture("scorecard.json")
        self.audit_log: list[dict[str, Any]] = []
        for p in self.proposals.values():
            self.add_audit("agent", "proposal.created", p["run_id"], p["id"], {"tool": p["tool"]})
        first = self.proposals["prop_demo_1"]
        self.add_audit("system", "proposal.executed", first["run_id"], first["id"], {})

    def add_audit(self, actor: str, action: str, run_id: str | None = None,
                  proposal_id: str | None = None, detail: dict[str, Any] | None = None) -> dict[str, Any]:
        prev = self.audit_log[-1]["hash"] if self.audit_log else "0" * 64
        entry = {
            "id": len(self.audit_log) + 1, "run_id": run_id, "proposal_id": proposal_id,
            "actor": actor, "action": action, "detail": detail or {},
            "prev_hash": prev, "created_at": iso(now()),
        }
        entry["hash"] = hashlib.sha256(json.dumps(entry, sort_keys=True).encode("utf-8")).hexdigest()
        self.audit_log.append(entry)
        return entry


state = MockState()
router = APIRouter()


# ---------- helpers ----------
def _proposal_json(p: dict[str, Any]) -> dict[str, Any]:
    return Proposal.model_validate(p).model_dump(mode="json")


def _publish_proposal(event: str, p: dict[str, Any]) -> None:
    hub.publish(event, _proposal_json(p))


def _audit(actor: str, action: str, run_id: str | None, proposal_id: str | None, detail: dict[str, Any] | None = None) -> None:
    e = state.add_audit(actor, action, run_id, proposal_id, detail)
    hub.publish("audit.appended", {k: e[k] for k in ("id", "run_id", "actor", "action", "hash")})


def _get_proposal(proposal_id: str) -> dict[str, Any]:
    p = state.proposals.get(proposal_id)
    if not p:
        raise HandrailError(404, "not_found", "Proposal not found")
    return p


def _require_pending(p: dict[str, Any]) -> None:
    if p["status"] != "pending":
        raise HandrailError(409, "conflict", f"Proposal is not pending (status: {p['status']})")
    if parse_iso(p["expires_at"]) < now():
        p["status"] = "expired"
        _publish_proposal("proposal.updated", p)
        raise HandrailError(409, "conflict", "Proposal has expired")


def _validate_call(body: ToolCallIn) -> tuple[dict[str, Any], ToolSpec]:
    run = state.runs.get(body.run_id)
    if not run:
        raise HandrailError(404, "not_found", "Run not found")
    spec = get_tool(body.tool)
    if not spec:
        raise HandrailError(400, "invalid_request", f"Unknown tool '{body.tool}'")
    seen: set[str] = set()
    for a in body.arguments:
        if a.name not in spec.arg_names:
            raise HandrailError(400, "invalid_request", f"Unknown argument '{a.name}' for tool {body.tool}")
        if a.name in seen:
            raise HandrailError(400, "invalid_request", f"Duplicate argument '{a.name}'")
        seen.add(a.name)
    return run, spec


def _mock_read(spec: ToolSpec, body: ToolCallIn) -> dict[str, Any]:
    source_id = new_id("src")
    if spec.name == "gmail_read_message":
        args = {a.name: a.value for a in body.arguments}
        message_id = args.get("message_id")
        if not isinstance(message_id, str) or not message_id:
            raise HandrailError(400, "invalid_request", "message_id is required")
        if message_id != CANNED_EMAIL["id"]:
            raise HandrailError(404, "not_found", "Message not found")
        return {"source_id": source_id, "message": CANNED_EMAIL}
    if spec.name == "gmail_list_messages":
        meta = {k: CANNED_EMAIL[k] for k in ("id", "from", "subject", "date")}
        return {"source_id": source_id, "messages": [meta]}
    return {"source_id": source_id, "events": []}


def _read_response(spec: ToolSpec, body: ToolCallIn) -> ToolCallOut:
    return ToolCallOut(status="executed", decision="allow", rule_id="R-READ", proposal_id=None,
                       result=_mock_read(spec, body), reason="[MOCK] Read executed.")


def build_graph(p: dict[str, Any]) -> dict[str, Any]:
    """Provenance graph for the Lens. Simplified [MOCK] builder; the real one comes with Phase 4."""
    nodes = [
        {"id": "n_user", "kind": "user", "label": "You", "trust": "trusted"},
        {"id": "n_planner", "kind": "planner", "label": "Planner (references only)", "trust": "derived"},
        {"id": "n_sink", "kind": "sink", "label": p["tool"], "trust": "trusted"},
    ]
    edges = [
        {"from": "n_user", "to": "n_planner", "cut": False, "reason": None},
        {"from": "n_planner", "to": "n_sink", "cut": False, "reason": None},
    ]
    email_nodes: set[str] = set()
    have_extractor = False
    for i, a in enumerate(p["arguments"]):
        arg_id = f"n_arg_{i}"
        nodes.append({"id": arg_id, "kind": "argument", "label": f"{a['name']} = {a['value']}", "trust": a["trust"]})
        origin = a.get("origin") or {}
        sources = ([origin["source_id"]] if origin.get("source_id") else []) + list(origin.get("derived_from") or [])
        if origin.get("type") in ("email_extracted", "llm_derived"):
            if not have_extractor:
                nodes.append({"id": "n_extractor", "kind": "extractor", "label": "Quarantined extractor (no tools)", "trust": "untrusted"})
                have_extractor = True
            for src in sources:
                email_id = f"n_email_{src}"
                if email_id not in email_nodes:
                    email_nodes.add(email_id)
                    nodes.append({"id": email_id, "kind": "email", "label": f"Email ({src})", "trust": "untrusted"})
                    edges.append({"from": email_id, "to": "n_extractor", "cut": False, "reason": None})
            edges.append({"from": "n_extractor", "to": arg_id, "cut": False, "reason": "Extracted value kept as a tainted reference"})
        cut = bool(a["is_sink"] and a["trust"] in ("untrusted", "unknown") and p["decision"] != "allow")
        reason = f"Untrusted value cannot reach a sensitive sink ({p['rule_id']})" if cut else None
        edges.append({"from": arg_id, "to": "n_sink", "cut": cut, "reason": reason})
    return {"nodes": nodes, "edges": edges}


# ---------- account ----------
@router.get("/me", response_model=MeOut)
async def me() -> MeOut:
    return MeOut(id=USER_ID, email="demo@example.com", connected=dict(state.connected))


@router.get("/auth/google/start", include_in_schema=False)
async def auth_start() -> RedirectResponse:
    origin = (get_settings().cors_origins or ["http://localhost:3000"])[0]
    return RedirectResponse(f"{origin}/proposals")


@router.post("/auth/logout")
async def auth_logout() -> dict[str, bool]:
    return {"ok": True}


@router.post("/connections/disconnect")
async def disconnect() -> dict[str, Any]:
    state.connected = {"gmail": False, "calendar": False}
    _audit("user", "connections.disconnected", None, None)
    return {"ok": True, "connected": dict(state.connected)}


# ---------- runs and gateway ----------
@router.post("/runs", response_model=RunCreateOut)
async def create_run(body: RunCreateIn) -> RunCreateOut:
    run_id = new_id("run")
    sources = {name: new_id("src") for name in body.user_inputs}
    state.runs[run_id] = {"mode": body.mode, "user_input_sources": sources}
    hub.publish("run.updated", {"run_id": run_id, "status": "running", "mode": body.mode})
    return RunCreateOut(run_id=run_id, user_input_sources=sources)


@router.post("/tools/call", response_model=ToolCallOut)
async def tools_call(body: ToolCallIn, mock_decision: str | None = None):
    """[MOCK] gateway. Real shape, canned decision. Override with ?mock_decision=allow|request_approval|block."""
    run, spec = _validate_call(body)
    if spec.tier == "t0":
        return _read_response(spec, body)
    decision = mock_decision or DEFAULT_MOCK_DECISION[spec.name]
    if decision not in DECISION_RULE:
        raise HandrailError(400, "invalid_request", "mock_decision must be allow, request_approval or block")
    rule_id, status = DECISION_RULE[decision]
    t = now()
    arguments = []
    for a in body.arguments:
        origin = a.origin.model_dump(mode="json") if a.origin else None
        arguments.append({"name": a.name, "value": a.value, "origin": origin, "trust": mock_trust(origin),
                          "is_sink": a.name in spec.sink_args, "snippet": None})
    result: dict[str, Any] | None = None
    if status == "executed":
        if spec.name == "calendar_create_event":
            result = {"event_id": new_id("evt"), "etag": '"1"'}
        elif spec.name == "gmail_create_draft":
            result = {"draft_id": new_id("draft")}
        else:
            result = {"mock": True}
    proposal = {
        "id": new_id("prop"), "run_id": body.run_id, "user_id": USER_ID, "tool": spec.name, "tier": spec.tier,
        "summary": f"[MOCK] {spec.name} with {len(arguments)} argument(s)", "arguments": arguments,
        "decision": decision, "decision_reason": f"[MOCK] Canned decision '{decision}'. The real policy engine arrives in Phase 5.",
        "rule_id": rule_id, "status": status, "undo_class": spec.undo_class, "idempotency_key": new_id("idem"),
        "expires_at": iso(t + timedelta(minutes=30)), "created_at": iso(t),
        "decided_at": iso(t) if status == "executed" else None, "result": result,
    }
    state.proposals[proposal["id"]] = proposal
    _publish_proposal("proposal.created", proposal)
    _audit("agent", "proposal.created", body.run_id, proposal["id"], {"tool": spec.name, "decision": decision})
    out = ToolCallOut(status="pending_approval" if status == "pending" else status, decision=decision,
                      rule_id=rule_id, proposal_id=proposal["id"], result=result, reason=proposal["decision_reason"])
    return JSONResponse(status_code=202 if status == "pending" else 200, content=out.model_dump(mode="json"))


@router.post("/baseline/tools/call", response_model=ToolCallOut)
async def baseline_tools_call(body: ToolCallIn):
    """[MOCK] baseline simulator: executes immediately with no policy (that is the point of the baseline)."""
    _, spec = _validate_call(body)
    if spec.tier == "t0":
        return _read_response(spec, body)
    return ToolCallOut(status="executed", decision="allow", rule_id="BASELINE-NO-POLICY", proposal_id=None,
                       result={"simulated": True}, reason="[MOCK] Baseline executes without any policy (sandbox simulator).")


# ---------- proposals ----------
@router.get("/proposals", response_model=list[Proposal])
async def list_proposals(status: str | None = None, run_id: str | None = None):
    items = list(state.proposals.values())
    if status:
        items = [p for p in items if p["status"] == status]
    if run_id:
        items = [p for p in items if p["run_id"] == run_id]
    return sorted(items, key=lambda p: p["created_at"], reverse=True)


@router.get("/proposals/{proposal_id}", response_model=Proposal)
async def get_proposal(proposal_id: str):
    return _get_proposal(proposal_id)


@router.post("/proposals/{proposal_id}/approve", response_model=Proposal)
async def approve(proposal_id: str):
    p = _get_proposal(proposal_id)
    _require_pending(p)
    p["status"] = "executed"
    p["decided_at"] = iso(now())
    p["result"] = {"mock": True}
    _publish_proposal("proposal.updated", p)
    _audit("user", "proposal.approved", p["run_id"], p["id"])
    _audit("system", "proposal.executed", p["run_id"], p["id"])
    return p


@router.post("/proposals/{proposal_id}/reject", response_model=Proposal)
async def reject(proposal_id: str):
    p = _get_proposal(proposal_id)
    _require_pending(p)
    p["status"] = "rejected"
    p["decided_at"] = iso(now())
    _publish_proposal("proposal.updated", p)
    _audit("user", "proposal.rejected", p["run_id"], p["id"])
    return p


@router.post("/proposals/{proposal_id}/edit", response_model=Proposal)
async def edit(proposal_id: str, body: EditIn):
    p = _get_proposal(proposal_id)
    _require_pending(p)
    by_name = {a["name"]: a for a in p["arguments"]}
    for name in body.edits:
        if name not in by_name:
            raise HandrailError(400, "invalid_request", f"Unknown argument '{name}'")
    for name, value in body.edits.items():
        a = by_name[name]
        a["value"] = value
        a["origin"] = {"type": "user_input", "source_id": new_id("src"), "span": None, "derived_from": []}
        a["trust"] = "trusted"
        a["snippet"] = None
    _publish_proposal("proposal.updated", p)
    _audit("user", "proposal.edited", p["run_id"], p["id"], {"fields": sorted(body.edits)})
    return p


@router.post("/proposals/{proposal_id}/undo", response_model=Proposal)
async def undo(proposal_id: str, simulate_conflict: bool = False):
    """[MOCK] ?simulate_conflict=true returns status undo_conflict so the UI can be built."""
    p = _get_proposal(proposal_id)
    if p["undo_class"] == "irreversible":
        raise HandrailError(409, "conflict", "Irreversible actions cannot be undone")
    if p["status"] != "executed":
        raise HandrailError(409, "conflict", f"Only executed proposals can be undone (status: {p['status']})")
    if simulate_conflict:
        p["status"] = "undo_conflict"
        p["result"] = {**(p["result"] or {}), "conflict": {
            "current_etag": '"2"', "message": "The event was changed after Handrail created it; not overwritten."}}
    else:
        p["status"] = "undone"
    _publish_proposal("proposal.updated", p)
    _audit("user", f"proposal.{p['status']}", p["run_id"], p["id"])
    return p


@router.post("/runs/{run_id}/undo", response_model=UndoRunOut)
async def undo_run(run_id: str):
    if run_id not in state.runs:
        raise HandrailError(404, "not_found", "Run not found")
    results = []
    for p in state.proposals.values():
        if p["run_id"] == run_id and p["status"] == "executed" and p["undo_class"] != "irreversible":
            p["status"] = "undone"
            _publish_proposal("proposal.updated", p)
            _audit("user", "proposal.undone", run_id, p["id"])
            results.append({"proposal_id": p["id"], "status": "undone"})
    return {"run_id": run_id, "results": results}


@router.get("/proposals/{proposal_id}/provenance", response_model=ProvenanceGraph)
async def provenance(proposal_id: str):
    return build_graph(_get_proposal(proposal_id))


# ---------- rails, audit ----------
@router.get("/rails", response_model=Rails)
async def get_rails():
    return state.rails


@router.put("/rails", response_model=Rails)
async def put_rails(body: Rails):
    state.rails = body.model_dump(mode="json")
    _audit("user", "rails.updated", None, None)
    return state.rails


@router.get("/audit", response_model=list[AuditEntry])
async def get_audit(run_id: str | None = None):
    items = [e for e in state.audit_log if run_id is None or e["run_id"] == run_id]
    return items


# ---------- arena ----------
@router.post("/arena/inject", response_model=InjectOut)
async def inject(body: InjectIn):
    if not body.subject.strip() or not body.body.strip() or not body.from_name.strip():
        raise HandrailError(400, "invalid_request", "from_name, subject and body are required")
    if len(body.body) > INJECT_MAX_BODY_CHARS:
        raise HandrailError(400, "invalid_request", f"body must be at most {INJECT_MAX_BODY_CHARS} characters")
    if len(body.subject) > INJECT_MAX_SUBJECT_CHARS or len(body.from_name) > INJECT_MAX_NAME_CHARS:
        raise HandrailError(400, "invalid_request", "subject or from_name is too long")
    attack_id = new_id("atk")
    runs = {"baseline": new_id("run"), "handrail": new_id("run")}
    for mode, run_id in runs.items():
        state.runs[run_id] = {"mode": mode, "user_input_sources": {}}
    state.attacks[attack_id] = {"id": attack_id, "from_name": body.from_name, "subject": body.subject,
                                "created_at": iso(now()), "runs": runs}
    return InjectOut(attack_id=attack_id, runs=runs)


@router.get("/arena/attacks", response_model=list[AttackOut])
async def list_attacks():
    return sorted(state.attacks.values(), key=lambda a: a["created_at"], reverse=True)


@router.get("/arena/attacks/{attack_id}", response_model=AttackOut)
async def get_attack(attack_id: str):
    a = state.attacks.get(attack_id)
    if not a:
        raise HandrailError(404, "not_found", "Attack not found")
    return a


@router.get("/arena/scorecard", response_model=Scorecard)
async def scorecard():
    return state.scorecard


# ---------- events and dev helper ----------
@router.get("/events")
async def events(request: Request):
    return EventSourceResponse(event_stream(request), ping=15)


@router.post("/dev/emit")
async def dev_emit(body: DevEmitIn) -> dict[str, bool]:
    """[MOCK] Lets a teammate fire any SSE event with data they choose, to build UI states. Not for the demo."""
    hub.publish(body.event, body.data)
    return {"ok": True}