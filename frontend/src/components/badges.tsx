import type { Tier, Decision, ProposalStatus } from "@/lib/types";

const TIER_LABEL: Record<Tier, string> = {
  t0: "T0 · Read",
  t1: "T1 · Reversible",
  t2: "T2 · Visible",
  t3: "T3 · Destructive",
};

export function TierBadge({ tier }: { tier: Tier }) {
  return (
    <span className="font-mono text-xs px-2 py-0.5 rounded border border-paper/20 text-paper/70">
      {TIER_LABEL[tier] ?? tier}
    </span>
  );
}

const DECISION_STYLE: Record<Decision, string> = {
  allow: "bg-approve/15 text-approve border-approve/40",
  request_approval: "bg-caution/15 text-caution border-caution/40",
  block: "bg-block/15 text-block border-block/40",
};

const DECISION_LABEL: Record<Decision, string> = {
  allow: "Allow",
  request_approval: "Needs approval",
  block: "Blocked",
};

export function DecisionBadge({ decision }: { decision: Decision }) {
  return (
    <span
      className={`font-display text-xs font-semibold px-2.5 py-1 rounded-full border ${
        DECISION_STYLE[decision] ?? "border-paper/20 text-paper"
      }`}
    >
      {DECISION_LABEL[decision] ?? decision}
    </span>
  );
}

export function StatusBadge({ status }: { status: ProposalStatus }) {
  return (
    <span className="font-mono text-[11px] uppercase tracking-wide px-2 py-0.5 rounded bg-paper/10 text-paper/60">
      {status.replace(/_/g, " ")}
    </span>
  );
}