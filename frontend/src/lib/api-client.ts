import type {
  Proposal, ProposalStatus, EditIn, UndoRunOut, RunCreateIn, RunCreateOut,
  ProvenanceGraph, Rails, AuditEntry, MeOut, InjectIn, InjectOut, AttackOut,
  Scorecard, DevEmitIn, ErrorResponse, ErrorCode, HealthOut,
} from "./types";

const BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/v1";

export class ApiError extends Error {
  code: ErrorCode;
  details: Record<string, unknown>;
  status: number;

  constructor(status: number, body: ErrorResponse["error"]) {
    super(body.message);
    this.status = status;
    this.code = body.code;
    this.details = body.details;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options.headers,
    },
  });

  if (!res.ok) {
    let body: ErrorResponse["error"];
    try {
      const parsed: ErrorResponse = await res.json();
      body = parsed.error;
    } catch {
      body = { code: "upstream_error", message: `Request failed (${res.status})`, details: {} };
    }
    throw new ApiError(res.status, body);
  }

  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

function qs(params: Record<string, string | boolean | undefined>): string {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined);
  if (entries.length === 0) return "";
  const search = new URLSearchParams(entries.map(([k, v]) => [k, String(v)]));
  return `?${search.toString()}`;
}

// ---- Health ----
export const getHealth = () => request<HealthOut>("/healthz");

// ---- Me / Auth ----
export const getMe = () => request<MeOut>("/me");

// ---- Runs ----
export const createRun = (body: RunCreateIn) =>
  request<RunCreateOut>("/runs", { method: "POST", body: JSON.stringify(body) });

export const undoRun = (runId: string) =>
  request<UndoRunOut>(`/runs/${runId}/undo`, { method: "POST" });

// ---- Proposals ----
export const listProposals = (filters?: { status?: ProposalStatus; run_id?: string }) =>
  request<Proposal[]>(`/proposals${qs(filters ?? {})}`);

export const getProposal = (id: string) => request<Proposal>(`/proposals/${id}`);

export const approveProposal = (id: string) =>
  request<Proposal>(`/proposals/${id}/approve`, { method: "POST" });

export const rejectProposal = (id: string) =>
  request<Proposal>(`/proposals/${id}/reject`, { method: "POST" });

export const editProposal = (id: string, body: EditIn) =>
  request<Proposal>(`/proposals/${id}/edit`, { method: "POST", body: JSON.stringify(body) });

export const undoProposal = (id: string, simulateConflict?: boolean) =>
  request<Proposal>(`/proposals/${id}/undo${qs({ simulate_conflict: simulateConflict })}`, {
    method: "POST",
  });

export const getProvenance = (id: string) =>
  request<ProvenanceGraph>(`/proposals/${id}/provenance`);

// ---- Rails ----
export const getRails = () => request<Rails>("/rails");
export const putRails = (body: Rails) =>
  request<Rails>("/rails", { method: "PUT", body: JSON.stringify(body) });

// ---- Audit ----
export const getAudit = (runId?: string) =>
  request<AuditEntry[]>(`/audit${qs({ run_id: runId })}`);

// ---- Arena ----
export const getScorecard = () => request<Scorecard>("/arena/scorecard");

export const listAttacks = () => request<AttackOut[]>("/arena/attacks");
export const getAttack = (id: string) => request<AttackOut>(`/arena/attacks/${id}`);

// NOTE: /arena/attacks/{id}/replay has no defined return type in contracts v1.1 yet.
// Typed loosely until Deeksha J confirms the shape — ask when you get to the Replay page.
export const getAttackReplay = (id: string) =>
  request<unknown>(`/arena/attacks/${id}/replay`);

export const fuzzAttack = (id: string) =>
  request<unknown>(`/arena/attacks/${id}/fuzz`, { method: "POST" });

export const injectArena = (body: InjectIn) =>
  request<InjectOut>("/arena/inject", { method: "POST", body: JSON.stringify(body) });

// ---- Dev helpers (MOCK_MODE only) ----
export const devEmit = (body: DevEmitIn) =>
  request<void>("/dev/emit", { method: "POST", body: JSON.stringify(body) });