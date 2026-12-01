"use client";
import { useState } from "react";
import type { Proposal } from "@/lib/types";
import { approveProposal, rejectProposal, ApiError } from "@/lib/api-client";
import { TierBadge, DecisionBadge, StatusBadge } from "./badges";
import { TaintChip } from "./taint-chip";
import { useToast } from "./toast";

function humanizeTool(tool: string): string {
  return tool.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function ProposalCard({
  proposal,
  onUpdate,
}: {
  proposal: Proposal;
  onUpdate: (updated: Proposal) => void;
}) {
  const [pending, setPending] = useState<"approve" | "reject" | null>(null);
  const { showToast } = useToast();

  async function handle(action: "approve" | "reject") {
    setPending(action);
    try {
      const updated =
        action === "approve" ? await approveProposal(proposal.id) : await rejectProposal(proposal.id);
      onUpdate(updated);
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 409) {
          showToast("This proposal changed or expired — refresh to see its latest state.");
        } else if (err.status === 429) {
          showToast("Too many requests — slow down a moment and try again.");
        } else {
          showToast(err.message);
        }
      } else {
        showToast("Something went wrong talking to the backend.");
      }
    } finally {
      setPending(null);
    }
  }

  const isPending = proposal.status === "pending";

  return (
    <div className="rounded-xl border border-paper/10 bg-paper/5 p-5 flex flex-col gap-3">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <h3 className="font-display text-lg text-paper">{humanizeTool(proposal.tool)}</h3>
          <p className="font-body text-sm text-paper/70">{proposal.summary}</p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <TierBadge tier={proposal.tier} />
          <DecisionBadge decision={proposal.decision} />
          <StatusBadge status={proposal.status} />
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        {proposal.arguments.map((arg) => (
          <TaintChip key={arg.name} argument={arg} />
        ))}
      </div>

      <div className="font-mono text-xs text-paper/40">
        {proposal.rule_id} — {proposal.decision_reason}
      </div>

      {isPending && (
        <div className="flex gap-2 pt-1">
          <button
            onClick={() => handle("approve")}
            disabled={pending !== null}
            className="font-display text-sm px-4 py-2 rounded-lg bg-approve text-ink font-semibold disabled:opacity-50"
          >
            {pending === "approve" ? "Approving…" : "Approve"}
          </button>
          <button
            onClick={() => handle("reject")}
            disabled={pending !== null}
            className="font-display text-sm px-4 py-2 rounded-lg border border-block text-block disabled:opacity-50"
          >
            {pending === "reject" ? "Rejecting…" : "Reject"}
          </button>
        </div>
      )}
    </div>
  );
}