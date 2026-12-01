"use client";
import { useEffect, useState } from "react";
import { listProposals, ApiError } from "@/lib/api-client";
import { useHandrailEvents } from "@/lib/use-sse";
import type { Proposal } from "@/lib/types";
import { ProposalCard } from "@/components/proposal-card";

export default function ProposalsPage() {
  const [proposals, setProposals] = useState<Proposal[] | null>(null);
  const [error, setError] = useState<string | null>(null);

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
      setProposals((prev) => (prev ? [p, ...prev] : [p]));
    },
    "proposal.updated": (data) => {
      const p = data as Proposal;
      setProposals((prev) => (prev ? prev.map((existing) => (existing.id === p.id ? p : existing)) : prev));
    },
  });

  function handleUpdate(updated: Proposal) {
    setProposals((prev) => (prev ? prev.map((p) => (p.id === updated.id ? updated : p)) : prev));
  }

  return (
    <main className="min-h-screen px-6 py-10 max-w-3xl mx-auto flex flex-col gap-6">
      <h1 className="font-display text-3xl text-paper">Proposal Inbox</h1>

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

      {proposals && proposals.length > 0 && (
        <div className="flex flex-col gap-4">
          {proposals.map((p) => (
            <ProposalCard key={p.id} proposal={p} onUpdate={handleUpdate} />
          ))}
        </div>
      )}
    </main>
  );
}