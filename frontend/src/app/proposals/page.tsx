"use client";
import { useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { listProposals, ApiError } from "@/lib/api-client";
import { useHandrailEvents } from "@/lib/use-sse";
import type { Proposal, ProposalStatus } from "@/lib/types";
import { ProposalCard } from "@/components/proposal-card";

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
    return [...filtered].sort((a, b) => Number(b.status === "pending") - Number(a.status === "pending"));
  }, [proposals, filter]);

  return (
    <main className="min-h-screen bg-[#06070B] px-6 py-10 text-paper">
      <div className="mx-auto flex max-w-4xl flex-col gap-6">
        <div className="flex flex-col gap-2 border-b border-paper/10 pb-6">
          <span className="font-mono text-[10px] uppercase tracking-[0.25em] text-amber">
            Execution Gate Queue
          </span>
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="font-display text-3xl font-medium tracking-tight text-paper md:text-4xl">
              Proposal Inbox
            </h1>
            {counts.pending > 0 && (
              <span className="rounded-sm border border-amber/40 bg-amber/15 px-2.5 py-1 font-mono text-xs text-amber">
                {counts.pending} waiting
              </span>
            )}
          </div>
          <p className="font-body text-sm text-paper/65">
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
                className={`rounded-sm border px-3.5 py-1.5 font-mono text-xs uppercase tracking-wider transition-colors ${
                  active
                    ? "border-amber bg-paper text-[#06070B] font-semibold"
                    : "border-paper/15 bg-[#0C0E16] text-paper/65 hover:border-amber/40 hover:text-paper"
                }`}
              >
                {f.label}
                <span className={`ml-2 ${active ? "text-[#06070B]/70" : "text-paper/40"}`}>
                  {counts[f.key]}
                </span>
              </button>
            );
          })}
        </div>

        {error && (
          <div className="flex items-center justify-between rounded-lg border border-block/40 bg-block/10 p-4 text-paper">
            <span>{error}</span>
            <button onClick={load} className="font-mono text-xs uppercase underline text-amber">
              Retry
            </button>
          </div>
        )}

        {proposals === null && !error && (
          <p className="font-mono text-xs text-paper/50">Loading proposals...</p>
        )}

        {proposals !== null && proposals.length === 0 && (
          <p className="font-body text-sm text-paper/50">
            No proposals yet — they&apos;ll appear here the moment the agent requests an action.
          </p>
        )}

        {proposals !== null && proposals.length > 0 && visible.length === 0 && (
          <p className="font-body text-sm text-paper/50">No proposals match this filter.</p>
        )}

        <div className="flex flex-col gap-4">
          <AnimatePresence initial={false}>
            {visible.map((p) => (
              <motion.div
                key={p.id}
                layout
                initial={{ opacity: 0, y: -10 }}
                animate={{ opacity: p.status === "pending" ? 1 : 0.8, y: 0 }}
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
      </div>
    </main>
  );
}