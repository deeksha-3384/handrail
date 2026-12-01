"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  listProposals,
  getAudit,
  undoProposal,
  undoRun,
  ApiError,
} from "@/lib/api-client";
import { useHandrailEvents } from "@/lib/use-sse";
import type { Proposal, AuditEntry, UndoClass } from "@/lib/types";
import { TierBadge, DecisionBadge, StatusBadge } from "@/components/badges";
import { useToast } from "@/components/toast";

function humanizeTool(tool: string): string {
  return tool.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function formatTime(iso?: string | null): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return iso;
  }
}

const UNDO_CLASS_UI: Record<UndoClass, { label: string; style: string }> = {
  reversible: {
    label: "Reversible",
    style: "border-approve/40 bg-approve/10 text-approve",
  },
  conditional: {
    label: "Conditional Undo",
    style: "border-amber/40 bg-amber/10 text-amber",
  },
  irreversible: {
    label: "Irreversible",
    style: "border-block/50 bg-block/15 text-block",
  },
};

export default function TimelinePage() {
  const { showToast } = useToast();
  const [tab, setTab] = useState<"runs" | "audit">("runs");
  const [proposals, setProposals] = useState<Proposal[] | null>(null);
  const [audit, setAudit] = useState<AuditEntry[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [simulateConflict, setSimulateConflict] = useState(false);

  async function load() {
    setError(null);
    try {
      const [pData, aData] = await Promise.all([listProposals(), getAudit()]);
      setProposals(pData);
      setAudit(aData);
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
    "audit.appended": (data) => {
      const entry = data as AuditEntry;
      setAudit((prev) => {
        if (!prev) return [entry];
        if (prev.some((x) => x.id === entry.id)) return prev;
        return [entry, ...prev];
      });
    },
  });

  function reportError(err: unknown) {
    if (err instanceof ApiError) {
      if (err.status === 409) {
        showToast(err.message || "Undo conflict — external state changed before rollback.");
      } else if (err.status === 429) {
        showToast("Too many requests — try again in a moment.");
      } else {
        showToast(err.message);
      }
    } else {
      showToast("Something went wrong talking to the backend.");
    }
  }

  async function handleUndoProposal(p: Proposal) {
    setBusyId(p.id);
    try {
      const updated = await undoProposal(p.id, simulateConflict || undefined);
      setProposals((prev) =>
        prev ? prev.map((item) => (item.id === updated.id ? updated : item)) : prev
      );
      if (updated.status === "undo_conflict") {
        showToast("Undo conflict detected — external resource was modified.");
      } else {
        showToast(`Undone: ${humanizeTool(p.tool)}`, "info");
      }
    } catch (err) {
      reportError(err);
      await load();
    } finally {
      setBusyId(null);
    }
  }

  async function handleUndoRun(runId: string) {
    setBusyId(runId);
    try {
      const res = await undoRun(runId);
      const statusMap = new Map(res.results.map((r) => [r.proposal_id, r.status]));
      setProposals((prev) =>
        prev
          ? prev.map((p) => {
              const nextStatus = statusMap.get(p.id);
              return nextStatus ? { ...p, status: nextStatus } : p;
            })
          : prev
      );
      const conflicts = res.results.filter((r) => r.status === "undo_conflict").length;
      const undone = res.results.filter((r) => r.status === "undone").length;
      if (conflicts > 0) {
        showToast(`Run undo finished: ${undone} undone, ${conflicts} conflict(s).`);
      } else {
        showToast(`Whole-run undo complete (${undone} action${undone === 1 ? "" : "s"} rolled back).`, "info");
      }
    } catch (err) {
      reportError(err);
    } finally {
      setBusyId(null);
    }
  }

  const groupedRuns = useMemo(() => {
    if (!proposals) return [];
    const map = new Map<string, Proposal[]>();
    for (const p of proposals) {
      const list = map.get(p.run_id) ?? [];
      list.push(p);
      map.set(p.run_id, list);
    }
    return Array.from(map.entries()).map(([runId, items]) => {
      const canUndoRun = items.some(
        (p) => p.status === "executed" && p.undo_class !== "irreversible"
      );
      return { runId, items, canUndoRun };
    });
  }, [proposals]);

  return (
    <main className="min-h-screen bg-[#06070B] px-6 py-10 max-w-5xl mx-auto flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-paper/10 pb-6">
        <div className="flex flex-col gap-2">
          <span className="font-mono text-[10px] uppercase tracking-[0.25em] text-amber">
            Execution Ledger · Rollback Control
          </span>
          <h1 className="font-display text-3xl font-medium tracking-tight text-paper md:text-4xl">
            Timeline &amp; Undo
          </h1>
          <p className="font-body text-sm text-paper/60 max-w-xl">
            Inspect every agent run chronologically, roll back individual actions or entire runs,
            and verify tamper-evident audit hashes.
          </p>
        </div>

        <div className="flex flex-col items-end gap-3">
          <div className="flex rounded-sm border border-paper/15 bg-[#0B0E17] p-1">
            <button
              type="button"
              onClick={() => setTab("runs")}
              className={`px-3.5 py-1.5 rounded-sm font-mono text-xs uppercase tracking-wider transition-colors ${
                tab === "runs"
                  ? "bg-paper text-[#06070B] font-semibold"
                  : "text-paper/60 hover:text-paper"
              }`}
            >
              Runs ({groupedRuns.length})
            </button>
            <button
              type="button"
              onClick={() => setTab("audit")}
              className={`px-3.5 py-1.5 rounded-sm font-mono text-xs uppercase tracking-wider transition-colors ${
                tab === "audit"
                  ? "bg-paper text-[#06070B] font-semibold"
                  : "text-paper/60 hover:text-paper"
              }`}
            >
              Audit Log ({audit?.length ?? 0})
            </button>
          </div>

          {tab === "runs" && (
            <label className="flex items-center gap-2 cursor-pointer font-mono text-[11px] text-paper/55 hover:text-paper">
              <input
                type="checkbox"
                checked={simulateConflict}
                onChange={(e) => setSimulateConflict(e.target.checked)}
                className="accent-amber"
              />
              <span>Simulate undo conflict (mock)</span>
            </label>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-sm border border-block/40 bg-block/10 text-paper p-4 flex items-center justify-between">
          <span className="font-mono text-xs">{error}</span>
          <button
            onClick={load}
            className="font-display text-xs uppercase tracking-wider underline text-amber"
          >
            Retry
          </button>
        </div>
      )}

      {proposals === null && !error && (
        <p className="font-mono text-xs text-paper/50">Loading timeline...</p>
      )}

      {tab === "runs" && proposals !== null && (
        <div className="flex flex-col gap-6">
          {groupedRuns.length === 0 ? (
            <div className="rounded-sm border border-paper/10 bg-[#0B0E17] p-8 text-center">
              <p className="font-body text-sm text-paper/60">
                No runs recorded yet. Actions approved or blocked in the Proposal Inbox will appear here.
              </p>
            </div>
          ) : (
            groupedRuns.map(({ runId, items, canUndoRun }) => (
              <section
                key={runId}
                className="rounded-sm border border-paper/12 bg-[#0B0E17] overflow-hidden"
              >
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-paper/10 bg-[#0F1320] px-5 py-3.5">
                  <div className="flex items-center gap-3">
                    <span className="h-2 w-2 rounded-full bg-amber" />
                    <span className="font-mono text-xs font-semibold text-paper">
                      {runId}
                    </span>
                    <span className="font-mono text-[11px] text-paper/45">
                      {items.length} action{items.length === 1 ? "" : "s"}
                    </span>
                  </div>

                  <button
                    type="button"
                    onClick={() => handleUndoRun(runId)}
                    disabled={!canUndoRun || busyId !== null}
                    className="font-mono text-[11px] uppercase tracking-wider px-3.5 py-1.5 rounded-sm border border-amber/50 text-amber hover:bg-amber hover:text-[#06070B] font-semibold transition-colors disabled:opacity-35 disabled:hover:bg-transparent disabled:hover:text-amber"
                  >
                    {busyId === runId ? "Rolling back..." : "Undo Entire Run"}
                  </button>
                </div>

                <div className="divide-y divide-paper/8">
                  {items.map((p) => {
                    const undoMeta = UNDO_CLASS_UI[p.undo_class] ?? UNDO_CLASS_UI.conditional;
                    const isExecuted = p.status === "executed";
                    const isIrreversible = p.undo_class === "irreversible";
                    const isConflict = p.status === "undo_conflict";

                    return (
                      <div
                        key={p.id}
                        className={`p-5 flex flex-col gap-3 ${
                          isConflict ? "bg-block/8" : ""
                        }`}
                      >
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div className="flex flex-col gap-1">
                            <div className="flex items-center gap-2.5 flex-wrap">
                              <span className="font-mono text-[11px] text-paper/40">
                                {formatTime(p.decided_at ?? p.created_at)}
                              </span>
                              <h3 className="font-display text-base font-medium text-paper">
                                {humanizeTool(p.tool)}
                              </h3>
                              <span
                                className={`font-mono text-[10px] uppercase px-2 py-0.5 rounded-sm border ${undoMeta.style}`}
                              >
                                {undoMeta.label}
                              </span>
                            </div>
                            <p className="font-body text-sm text-paper/70">{p.summary}</p>
                          </div>

                          <div className="flex items-center gap-2 flex-wrap">
                            <TierBadge tier={p.tier} />
                            <DecisionBadge decision={p.decision} />
                            <StatusBadge status={p.status} />
                          </div>
                        </div>

                        {isConflict && (
                          <div className="rounded-sm border border-block/40 bg-block/10 px-3.5 py-2 font-mono text-xs text-block">
                            Undo Conflict: External state changed after execution. Manual review required.
                          </div>
                        )}

                        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                          <div className="flex items-center gap-4 font-mono text-[11px] text-paper/45">
                            <span>{p.rule_id}</span>
                            <Link
                              href={`/lens/${p.id}`}
                              className="text-paper/65 hover:text-amber transition-colors"
                            >
                              Provenance Lens →
                            </Link>
                          </div>

                          <div className="flex items-center gap-2">
                            {isIrreversible && isExecuted && (
                              <span className="font-mono text-[11px] text-block/80">
                                Cannot undo irreversible external write
                              </span>
                            )}
                            {isExecuted && !isIrreversible && (
                              <button
                                type="button"
                                onClick={() => handleUndoProposal(p)}
                                disabled={busyId !== null}
                                className="font-mono text-[11px] uppercase tracking-wider px-3 py-1.5 rounded-sm border border-paper/25 text-paper/85 hover:border-amber hover:text-amber transition-colors disabled:opacity-40"
                              >
                                {busyId === p.id ? "Undoing..." : "Undo Action"}
                              </button>
                            )}
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>
            ))
          )}
        </div>
      )}

      {tab === "audit" && audit !== null && (
        <section className="rounded-sm border border-paper/12 bg-[#0B0E17] overflow-hidden">
          {audit.length === 0 ? (
            <div className="p-8 text-center font-body text-sm text-paper/60">
              No audit entries recorded yet.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-paper/10 bg-[#0F1320] font-mono text-[11px] uppercase tracking-wider text-paper/50">
                    <th className="px-4 py-3">Time</th>
                    <th className="px-4 py-3">Actor</th>
                    <th className="px-4 py-3">Action</th>
                    <th className="px-4 py-3">Run / Proposal</th>
                    <th className="px-4 py-3">Chain Hash</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-paper/8 font-mono text-xs">
                  {audit.map((entry) => (
                    <tr key={entry.id} className="hover:bg-paper/5 transition-colors">
                      <td className="px-4 py-3 text-paper/55 whitespace-nowrap">
                        {formatTime(entry.created_at)}
                      </td>
                      <td className="px-4 py-3">
                        <span className="rounded-sm border border-paper/15 bg-[#06070B] px-2 py-0.5 text-[11px] text-amber">
                          {entry.actor}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-paper">{entry.action}</td>
                      <td className="px-4 py-3 text-paper/55">
                        {entry.proposal_id ?? entry.run_id ?? "—"}
                      </td>
                      <td className="px-4 py-3 text-paper/45">
                        {entry.hash.slice(0, 12)}...
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </main>
  );
}