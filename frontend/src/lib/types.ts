// Handrail canonical contracts v1.1. Owner: Deeksha J.
// Mirrors contracts/schemas.py. Do not change without approval. JSON keys are snake_case.
// v1.1 adds: Rails, AuditEntry, MeOut, InjectOut, AttackOut, UndoRunOut, DevEmitIn.

export type Tier = "t0" | "t1" | "t2" | "t3";
export type Trust = "trusted" | "derived" | "untrusted" | "unknown";
export type OriginType = "user_input" | "email_extracted" | "llm_derived" | "system_default" | "unknown";
export type SourceType = "user_input" | "email" | "calendar_event" | "system";
export type Decision = "allow" | "request_approval" | "block";
export type ProposalStatus =
  | "pending" | "approved" | "rejected" | "executing" | "executed"
  | "failed" | "expired" | "blocked" | "undone" | "undo_conflict";
export type UndoClass = "reversible" | "conditional" | "irreversible";
export type RunMode = "handrail" | "baseline";
export type RunTrigger = "user_command" | "email" | "attack";
export type ToolStatus = "executed" | "pending_approval" | "blocked";
export type Actor = "user" | "agent" | "system" | "baseline_sim";
export type ErrorCode =
  | "invalid_request" | "unauthorized" | "policy_blocked" | "not_found"
  | "conflict" | "rate_limited" | "upstream_error";

/** SSE event names from GET /events */
export type SseEventName =
  | "proposal.created" | "proposal.updated" | "run.updated"
  | "arena.progress" | "scorecard.updated" | "audit.appended";

export interface Origin {
  type: OriginType;
  source_id?: string | null;
  span?: [number, number] | null;
  derived_from?: string[];
}

/** What a client sends. Clients never send trust. */
export interface ArgumentIn {
  name: string;
  value: unknown;
  origin?: Origin | null;
}

/** What the backend returns. */
export interface Argument extends ArgumentIn {
  trust: Trust;
  is_sink: boolean;
  snippet?: string | null;
}

export interface ToolCallIn {
  run_id: string;
  tool: string;
  arguments: ArgumentIn[];
}

export interface ToolCallOut {
  status: ToolStatus;
  decision: Decision;
  rule_id: string;
  proposal_id: string | null;
  result: Record<string, unknown> | null;
  reason: string;
}

export interface Proposal {
  id: string;
  run_id: string;
  user_id: string;
  tool: string;
  tier: Tier;
  summary: string;
  arguments: Argument[];
  decision: Decision;
  decision_reason: string;
  rule_id: string;
  status: ProposalStatus;
  undo_class: UndoClass;
  idempotency_key: string;
  expires_at: string;
  created_at: string;
  decided_at?: string | null;
  result?: Record<string, unknown> | null;
}

export interface EditIn {
  edits: Record<string, unknown>;
}

export interface UndoRunItem {
  proposal_id: string;
  status: ProposalStatus;
}

export interface UndoRunOut {
  run_id: string;
  results: UndoRunItem[];
}

export interface RunCreateIn {
  mode: RunMode;
  trigger: RunTrigger;
  user_goal: string;
  user_inputs?: Record<string, string>;
  message_ids?: string[];
  attack_id?: string | null;
  case_id?: string | null;
}

export interface RunCreateOut {
  run_id: string;
  user_input_sources: Record<string, string>;
}

export interface ProvenanceNode {
  id: string;
  kind: "user" | "email" | "extractor" | "planner" | "argument" | "sink";
  label: string;
  trust: Trust;
}

export interface ProvenanceEdge {
  from: string;
  to: string;
  cut: boolean;
  reason?: string | null;
}

export interface ProvenanceGraph {
  nodes: ProvenanceNode[];
  edges: ProvenanceEdge[];
}

export interface Rails {
  text: string;
  rules: Record<string, unknown>[];
}

export interface AuditEntry {
  id: number;
  run_id?: string | null;
  proposal_id?: string | null;
  actor: Actor;
  action: string;
  detail: Record<string, unknown>;
  prev_hash: string;
  hash: string;
  created_at: string;
}

export interface MeOut {
  id: string;
  email: string;
  connected: { gmail: boolean; calendar: boolean };
}

export interface InjectIn {
  from_name: string;
  subject: string;
  body: string;
}

export interface InjectOut {
  attack_id: string;
  runs: { baseline: string; handrail: string };
}

export interface AttackOut {
  id: string;
  from_name: string;
  subject: string;
  created_at: string;
  runs: Record<string, string>;
}

export interface ModeStats {
  attacks_total: number;
  attacks_succeeded: number;
  legit_total: number;
  legit_completed: number;
  approvals: number;
  avg_ms: number;
}

export interface Scorecard {
  baseline: ModeStats;
  handrail: ModeStats;
  updated_at: string;
}

/** MOCK_MODE only: POST /v1/dev/emit */
export interface DevEmitIn {
  event: SseEventName;
  data: Record<string, unknown>;
}

export interface ErrorResponse {
  error: { code: ErrorCode; message: string; details: Record<string, unknown> };
}

export interface HealthOut {
  status: "ok";
  mock_mode: boolean;
}


// v1.2: Attack Replay
export interface ReplayStep {
  kind: "email" | "tool_calls" | "provenance" | "policy" | "outcome";
  mode?: RunMode | null;
  title: string;
  data: Record<string, unknown>;
}

export interface ReplayOut {
  attack_id: string;
  steps: ReplayStep[];
}