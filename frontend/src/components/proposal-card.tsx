"use client";
import { useState } from "react";
import Link from "next/link";
import type { Proposal } from "@/lib/types";
import { approveProposal, rejectProposal, editProposal, ApiError } from "@/lib/api-client";
import { TierBadge, DecisionBadge, StatusBadge } from "./badges";
import { TaintChip } from "./taint-chip";
import { useToast } from "./toast";

function humanizeTool(tool: string): string {
  return tool.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

type Action = "approve" | "reject" | "save";

export function ProposalCard({
  proposal,
  onUpdate,
}: {
  proposal: Proposal;
  onUpdate: (updated: Proposal) => void;
}) {
  const [pending, setPending] = useState<Action | null>(null);
  const [editing, setEditing] = useState(false);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const { showToast } = useToast();

  const isPending = proposal.status === "pending";
  const editableArgs = proposal.arguments.filter((a) => typeof a.value === "string");

  function reportError(err: unknown) {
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
  }

  async function handle(action: "approve" | "reject") {
    setPending(action);
    try {
      const updated =
        action === "approve" ? await approveProposal(proposal.id) : await rejectProposal(proposal.id);
      onUpdate(updated);
    } catch (err) {
      reportError(err);
    } finally {
      setPending(null);
    }
  }

  function startEdit() {
    const initial: Record<string, string> = {};
    for (const a of editableArgs) initial[a.name] = a.value as string;
    setDrafts(initial);
    setEditing(true);
  }

  function cancelEdit() {
    setEditing(false);
    setDrafts({});
  }

  async function saveEdit() {
    const edits: Record<string, unknown> = {};
    for (const a of editableArgs) {
      if (drafts[a.name] !== a.value) edits[a.name] = drafts[a.name];
    }
    if (Object.keys(edits).length === 0) {
      showToast("No changes to save.", "info");
      return;
    }
    setPending("save");
    try {
      const updated = await editProposal(proposal.id, { edits });
      onUpdate(updated);
      setEditing(false);
      setDrafts({});
    } catch (err) {
      reportError(err);
    } finally {
      setPending(null);
    }
  }

  return (
    <div className="relative overflow-hidden rounded-sm border border-paper/12 bg-[#0B0E17]/95 p-5 flex flex-col gap-3.5 transition-colors hover:border-amber/40">
      {isPending && (
        <span className="absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r from-block via-amber to-amber" />
      )}

      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <div className="flex items-center gap-2.5">
            <h3 className="font-display text-lg font-medium text-paper">
              {humanizeTool(proposal.tool)}
            </h3>
            <span className="font-mono text-[11px] text-paper/35">
              {proposal.id}
            </span>
          </div>
          <p className="mt-1 font-body text-sm text-paper/70">{proposal.summary}</p>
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

      {editing && (
        <div className="rounded-sm border border-rail/40 bg-[#07090F] p-3.5 flex flex-col gap-3">
          <p className="font-body text-xs text-paper/60">
            Edit values below. Anything you change is treated as coming from you, and the backend
            re-checks the policy when you save.
          </p>
          {editableArgs.map((a) => (
            <label key={a.name} className="flex flex-col gap-1">
              <span className="font-mono text-xs text-paper/60">{a.name}</span>
              <input
                type="text"
                value={drafts[a.name] ?? ""}
                onChange={(e) => setDrafts((d) => ({ ...d, [a.name]: e.target.value }))}
                disabled={pending !== null}
                className="font-mono text-sm rounded-sm border border-paper/20 bg-[#0B0E17] px-3 py-2 text-paper focus:outline-none focus:border-amber"
              />
            </label>
          ))}
          <div className="flex gap-2">
            <button
              onClick={saveEdit}
              disabled={pending !== null}
              className="font-display text-xs uppercase tracking-wider px-4 py-2 rounded-sm bg-rail text-ink font-semibold disabled:opacity-50"
            >
              {pending === "save" ? "Saving..." : "Save"}
            </button>
            <button
              onClick={cancelEdit}
              disabled={pending !== null}
              className="font-display text-xs uppercase tracking-wider px-4 py-2 rounded-sm border border-paper/25 text-paper/80 disabled:opacity-50"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-paper/8 pt-3">
        <div className="font-mono text-xs text-paper/45">
          <span className="text-amber/80">{proposal.rule_id}</span> — {proposal.decision_reason}
        </div>
        <Link
          href={`/lens/${proposal.id}`}
          className="font-mono text-[11px] uppercase tracking-wider text-paper/60 hover:text-amber transition-colors"
        >
          Provenance Lens →
        </Link>
      </div>

      {isPending && !editing && (
        <div className="flex gap-2.5 pt-1 flex-wrap">
          <button
            onClick={() => handle("approve")}
            disabled={pending !== null}
            className="font-display text-xs uppercase tracking-wider px-4 py-2 rounded-sm bg-approve text-ink font-semibold hover:opacity-90 disabled:opacity-50"
          >
            {pending === "approve" ? "Approving..." : "Approve"}
          </button>
          {editableArgs.length > 0 && (
            <button
              onClick={startEdit}
              disabled={pending !== null}
              className="font-display text-xs uppercase tracking-wider px-4 py-2 rounded-sm border border-amber/50 text-amber hover:bg-amber/10 disabled:opacity-50"
            >
              Edit
            </button>
          )}
          <button
            onClick={() => handle("reject")}
            disabled={pending !== null}
            className="font-display text-xs uppercase tracking-wider px-4 py-2 rounded-sm border border-block/60 text-block hover:bg-block/10 disabled:opacity-50"
          >
            {pending === "reject" ? "Rejecting..." : "Reject"}
          </button>
        </div>
      )}
    </div>
  );
}