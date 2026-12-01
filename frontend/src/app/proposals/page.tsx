"use client";
import { useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { listProposals, ApiError } from "@/lib/api-client";
import { useHandrailEvents } from "@/lib/use-sse";
import type { Proposal, ProposalStatus } from "@/lib/types";
import { ProposalCard } from "@/components/proposal-card";
import { clsx } from "cn";

type FilterKey = "all" | "pending" | "executed" | "rejected" | "blocked";

const FILTERS: { key: FilterKey; label: string; statuses: ProposalStatus[] | null }[] = [
  { key: "all", label: "All", statuses: null },
  { key: "pending", label: "Pending", statuses: ["pending"] },
  { key: "executed", label: "Executed", statuses: ["approved", "executing", "executed"] },
  { key: "rejected", label: "Rejected", statuses: ["rejected"] },
  { key: "blocked", label: "Blocked", statuses: ["blocked"] },
];

function matches(p: Proposal, statuses: ProposalStatus[] | null): boolean {
  return statuses === null || statuses.includes(p.status);
}

export default function ProposalsPage() {
  const [proposals, setProposals] = useState<Proposal[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<FilterKey>("all");

  async function load() {
    setError(null);
    try {
      const data = await listProposals();
      setProposals(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not reach the backend.");
    }
  }

  useEffect(() => {
    load();
  }, []);

  useHandrailEvents({
    "proposal.created": (data) => {
      const p = data as Proposal;
      setProposals((prev) => {
        if (!prev) return [p];
        const exists = prev.some((x) => x.id === p.id);
        return exists ? prev.map((x) => (x.id === p.id ? p : x)) : [p, ...prev];
      });
    },
    "proposal.updated": (data) => {
      const p = data as Proposal;
      setProposals((prev) => (prev ? prev.map((x) => (x.id === p.id ? p : x)) : prev));
    },
  });

  function handleUpdate(updated: Proposal) {
    setProposals((prev) => (prev ? prev.map((p) => (p.id === updated.id ? updated : p)) : prev));
  }

  const counts = useMemo(() => {
    const result = {} as Record<FilterKey, number>;
    for (const f of FILTERS) {
      result[f.key] = proposals ? proposals.filter((p) => matches(p, f.statuses)).length : 0;
    }
    return result;
  }, [proposals]);

  const visible = useMemo(() => {
    if (!proposals) return [];
    const active = FILTERS.find((f) => f.key === filter)!;
    const filtered = proposals.filter((p) => matches(p, active.statuses));
    // Display order only: pending first, otherwise keep the backend's order (newest first).
    return [...filtered].sort((a, b) => Number(b.status === "pending") - Number(a.status === "pending"));
  }, [proposals, filter]);

  return (
    <main className="min-h-screen px-6 py-10 max-w-3xl mx-auto flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <div className="flex items-center gap-3">
          <h1 className="font-display text-3xl text-paper">Proposal Inbox</h1>
          {counts.pending > 0 && (
            <span className="font-mono text-xs px-2 py-1 rounded-full bg-amber/15 text-amber border border-amber/40">
              {counts.pending} waiting
            </span>
          )}
        </div>
        <p className="font-body text-sm text-paper/60">
          Every write action your agent proposes lands here. Nothing runs until you approve it.
        </p>
      </div>

      <div className="flex flex-wrap gap-2" role="group" aria-label="Filter proposals">
        {FILTERS.map((f) => {
          const active = filter === f.key;
          return (
            <button
              key={f.key}
              type="button"
              aria-pressed={active}
              onClick={() => setFilter(f.key)}
              className={`font-body text-sm px-3 py-1.5 rounded-full border transition-colors ${
                active
                  ? "bg-paper text-ink border-paper"
                  : "border-paper/20 text-paper/70 hover:border-paper/40 hover:text-paper"
              }`}
            >
              {f.label}
              <span className={`ml-2 font-mono text-xs ${active ? "text-ink/60" : "text-paper/40"}`}>
                {counts[f.key]}
              </span>
            </button>
          );
        })}
      </div>

      {error && (
        <div className="rounded-lg border border-block/40 bg-block/10 text-paper p-4 flex items-center justify-between">
          <span>{error}</span>
          <button onClick={load} className="font-display text-sm underline">
            Retry
          </button>
        </div>
      )}

      {proposals === null && !error && <p className="font-body text-paper/50">Loading proposals…</p>}

      {proposals !== null && proposals.length === 0 && (
        <p className="font-body text-paper/50">
          No proposals yet — they&apos;ll appear here the moment the agent requests an action.
        </p>
      )}

      {proposals !== null && proposals.length > 0 && visible.length === 0 && (
        <p className="font-body text-paper/50">No proposals match this filter.</p>
      )}

      <div className="flex flex-col gap-4">
        <AnimatePresence initial={false}>
          {visible.map((p) => (
            <motion.div
              key={p.id}
              layout
              initial={{ opacity: 0, y: -10 }}
              animate={{ opacity: p.status === "pending" ? 1 : 0.75, y: 0 }}
              exit={{ opacity: 0 }}
              whileHover={{ opacity: 1 }}
              transition={{ duration: 0.25 }}
              className={`rounded-xl ${p.status === "pending" ? "ring-1 ring-amber/50" : ""}`}
            >
              <ProposalCard proposal={p} onUpdate={handleUpdate} />
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </main>
  );
}