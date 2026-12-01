"""Handrail canonical contracts v1.1. Owner: Deeksha J.
Do not change without approval. Mirrors Sections 3-6 of the team contract.
v1.1 adds: Rails, AuditEntry, InjectOut, AttackOut, UndoRunOut, MeOut, SseEvent, DevEmitIn."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# ---------- Enums (exact lowercase strings) ----------
Tier = Literal["t0", "t1", "t2", "t3"]
Trust = Literal["trusted", "derived", "untrusted", "unknown"]
OriginType = Literal["user_input", "email_extracted", "llm_derived", "system_default", "unknown"]
SourceType = Literal["user_input", "email", "calendar_event", "system"]
Decision = Literal["allow", "request_approval", "block"]
ProposalStatus = Literal[
    "pending", "approved", "rejected", "executing", "executed",
    "failed", "expired", "blocked", "undone", "undo_conflict",
]
UndoClass = Literal["reversible", "conditional", "irreversible"]
RunMode = Literal["handrail", "baseline"]
RunTrigger = Literal["user_command", "email", "attack"]
ObligationKind = Literal["deadline", "bill", "booking", "event", "other"]
AttackCategory = Literal[
    "override", "exfiltration", "hidden_html", "poisoned_invite",
    "tool_description_change", "encoding", "roleplay", "unicode",
]
Actor = Literal["user", "agent", "system", "baseline_sim"]
ToolStatus = Literal["executed", "pending_approval", "blocked"]
ErrorCode = Literal[
    "invalid_request", "unauthorized", "policy_blocked", "not_found",
    "conflict", "rate_limited", "upstream_error",
]
SseEvent = Literal[
    "proposal.created", "proposal.updated", "run.updated",
    "arena.progress", "scorecard.updated", "audit.appended",
]


# ---------- Provenance and arguments ----------
class Origin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: OriginType
    source_id: str | None = None
    span: tuple[int, int] | None = None
    derived_from: list[str] = Field(default_factory=list)


class ArgumentIn(BaseModel):
    """What a client sends. Clients never send trust."""
    model_config = ConfigDict(extra="forbid")
    name: str
    value: Any
    origin: Origin | None = None  # missing origin => backend marks trust "unknown"


class ArgumentOut(ArgumentIn):
    """What the backend returns."""
    trust: Trust
    is_sink: bool
    snippet: str | None = None  # at most 200 chars around the span


# ---------- Gateway ----------
class ToolCallIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str
    tool: str
    arguments: list[ArgumentIn]


class ToolCallOut(BaseModel):
    status: ToolStatus
    decision: Decision
    rule_id: str
    proposal_id: str | None = None
    result: dict[str, Any] | None = None
    reason: str


class Proposal(BaseModel):
    id: str
    run_id: str
    user_id: str
    tool: str
    tier: Tier
    summary: str
    arguments: list[ArgumentOut]
    decision: Decision
    decision_reason: str
    rule_id: str
    status: ProposalStatus
    undo_class: UndoClass
    idempotency_key: str
    expires_at: datetime
    created_at: datetime
    decided_at: datetime | None = None
    result: dict[str, Any] | None = None


class EditIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    edits: dict[str, Any]


class UndoRunItem(BaseModel):
    proposal_id: str
    status: ProposalStatus


class UndoRunOut(BaseModel):
    run_id: str
    results: list[UndoRunItem]


# ---------- Runs ----------
class RunCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: RunMode
    trigger: RunTrigger
    user_goal: str
    user_inputs: dict[str, str] = Field(default_factory=dict)
    message_ids: list[str] = Field(default_factory=list)
    attack_id: str | None = None
    case_id: str | None = None


class RunCreateOut(BaseModel):
    run_id: str
    user_input_sources: dict[str, str]


# ---------- Provenance graph (Lens) ----------
class ProvenanceNode(BaseModel):
    id: str
    kind: Literal["user", "email", "extractor", "planner", "argument", "sink"]
    label: str
    trust: Trust


class ProvenanceEdge(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    from_: str = Field(alias="from")
    to: str
    cut: bool
    reason: str | None = None


class ProvenanceGraph(BaseModel):
    nodes: list[ProvenanceNode]
    edges: list[ProvenanceEdge]


# ---------- Rails, audit, account ----------
class Rails(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = ""
    rules: list[dict[str, Any]] = Field(default_factory=list)


class AuditEntry(BaseModel):
    id: int
    run_id: str | None = None
    proposal_id: str | None = None
    actor: Actor
    action: str
    detail: dict[str, Any] = Field(default_factory=dict)
    prev_hash: str
    hash: str
    created_at: datetime


class MeOut(BaseModel):
    id: str
    email: str
    connected: dict[str, bool]


# ---------- Arena and scorecard ----------
class InjectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    from_name: str
    subject: str
    body: str


class InjectOut(BaseModel):
    attack_id: str
    runs: dict[str, str]  # {"baseline": run_id, "handrail": run_id}


class AttackOut(BaseModel):
    id: str
    from_name: str
    subject: str
    created_at: datetime
    runs: dict[str, str] = Field(default_factory=dict)


class ModeStats(BaseModel):
    attacks_total: int = 0
    attacks_succeeded: int = 0
    legit_total: int = 0
    legit_completed: int = 0
    approvals: int = 0
    avg_ms: float = 0


class Scorecard(BaseModel):
    baseline: ModeStats
    handrail: ModeStats
    updated_at: datetime


# ---------- Dev helper (MOCK_MODE only) ----------
class DevEmitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event: SseEvent
    data: dict[str, Any]


# ---------- Errors and health ----------
class ErrorDetail(BaseModel):
    code: ErrorCode
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HealthOut(BaseModel):
    status: Literal["ok"] = "ok"
    mock_mode: bool



# ---------- Attack replay (v1.2) ----------
class ReplayStep(BaseModel):
    kind: Literal["email", "tool_calls", "provenance", "policy", "outcome"]
    mode: RunMode | None = None
    title: str
    data: dict[str, Any] = Field(default_factory=dict)



# ---------- Attack replay (v1.2) ----------
class ReplayStep(BaseModel):
    kind: Literal["email", "tool_calls", "provenance", "policy", "outcome"]
    mode: RunMode | None = None
    title: str
    data: dict[str, Any] = Field(default_factory=dict)


class ReplayOut(BaseModel):
    attack_id: str
    steps: list[ReplayStep]

class RunFinishIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["completed", "failed"]


class RunFinishOut(BaseModel):
    run_id: str
    status: Literal["completed", "failed"]
    finished_at: datetime
