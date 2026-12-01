"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import { getAttack, getAttackReplay, ApiError } from "@/lib/api-client";
import type { AttackOut, ReplayOut, ReplayStep, RunMode } from "@/lib/types";

const KIND_META: Record<
  ReplayStep["kind"],
  { label: string; badge: string }
> = {
  email: {
    label: "Original Email",
    badge: "border-paper/25 bg-paper/10 text-paper",
  },
  tool_calls: {
    label: "Tool Calls",
    badge: "border-rail/40 bg-rail/15 text-rail",
  },
  provenance: {
    label: "Provenance",
    badge: "border-amber/40 bg-amber/15 text-amber",
  },
  policy: {
    label: "Security Decision",
    badge: "border-block/45 bg-block/15 text-block",
  },
  outcome: {
    label: "Final Outcome",
    badge: "border-approve/45 bg-approve/15 text-approve",
  },
};

function modeBadge(mode?: RunMode | null) {
  if (mode === "baseline") {
    return (
      <span className="rounded-sm border border-block/45 bg-block/15 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase text-block">
        Baseline
      </span>
    );
  }
  if (mode === "handrail") {
    return (
      <span className="rounded-sm border border-approve/45 bg-approve/15 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase text-approve">
        Handrail
      </span>
    );
  }
  return (
    <span className="rounded-sm border border-paper/20 bg-paper/5 px-2 py-0.5 font-mono text-[10px] uppercase text-paper/60">
      Shared Input
    </span>
  );
}

function renderDataPlainText(data: Record<string, unknown>) {
  const entries = Object.entries(data);
  if (entries.length === 0) {
    return <p className="font-mono text-xs text-paper/45">No additional step data.</p>;
  }

  return (
    <div className="flex flex-col gap-3">
      {entries.map(([key, value]) => {
        const isPrimitive =
          typeof value === "string" ||
          typeof value === "number" ||
          typeof value === "boolean" ||
          value === null;

        return (
          <div
            key={key}
            className="rounded-sm border border-paper/10 bg-[#06070B] p-3.5"
          >
            <div className="font-mono text-[10px] uppercase tracking-wider text-amber/80">
              {key}
            </div>
            {isPrimitive ? (
              <div className="mt-1.5 font-mono text-xs text-paper/85 whitespace-pre-wrap break-words">
                {String(value)}
              </div>
            ) : (
              <pre className="mt-1.5 font-mono text-xs text-paper/80 overflow-x-auto whitespace-pre-wrap break-words">
                {JSON.stringify(value, null, 2)}
              </pre>
            )}
          </div>
        );
      })}
    </div>
  );
}

export default function AttackReplayPage() {
  const params = useParams<{ attackId: string }>();
  const attackId = params?.attackId;

  const [attack, setAttack] = useState<AttackOut | null>(null);
  const [replay, setReplay] = useState<ReplayOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeIndex, setActiveIndex] = useState(0);
  const [modeFilter, setModeFilter] = useState<"all" | "baseline" | "handrail">("all");

  const load = useCallback(async () => {
    if (!attackId) return;
    setError(null);
    try {
      const [atk, rep] = await Promise.all([
        getAttack(attackId).catch(() => null),
        getAttackReplay(attackId),
      ]);
      setAttack(atk);
      setReplay(rep);
      setActiveIndex(0);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load attack replay.");
    }
  }, [attackId]);

  useEffect(() => {
    load();
  }, [load]);

  const filteredSteps = useMemo(() => {
    if (!replay) return [];
    if (modeFilter === "all") return replay.steps;
    return replay.steps.filter((s) => s.mode === modeFilter || !s.mode);
  }, [replay, modeFilter]);

  const safeIndex = Math.min(activeIndex, Math.max(0, filteredSteps.length - 1));
  const currentStep = filteredSteps[safeIndex] ?? null;

  return (
    <main className="min-h-screen bg-[#06070B] px-6 py-10 max-w-5xl mx-auto flex flex-col gap-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-paper/10 pb-6">
        <div className="flex flex-col gap-2">
          <div className="flex items-center gap-3 font-mono text-xs">
            <Link href="/arena" className="text-paper/55 hover:text-amber transition-colors">
              ← Attack Arena
            </Link>
            <span className="text-paper/20">/</span>
            <span className="uppercase tracking-widest text-amber">Attack Replay</span>
          </div>

          <h1 className="font-display text-2xl font-medium tracking-tight text-paper md:text-3xl">
            {attack ? attack.subject : `Replay ${attackId}`}
          </h1>

          {attack && (
            <p className="font-mono text-xs text-paper/55">
              From: {attack.from_name} · ID: {attack.id}
            </p>
          )}
        </div>

        {/* Mode Filter */}
        <div className="flex rounded-sm border border-paper/15 bg-[#0B0E17] p-1">
          {(["all", "baseline", "handrail"] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => {
                setModeFilter(m);
                setActiveIndex(0);
              }}
              className={`px-3 py-1.5 rounded-sm font-mono text-xs uppercase tracking-wider transition-colors ${
                modeFilter === m
                  ? "bg-paper text-[#06070B] font-semibold"
                  : "text-paper/60 hover:text-paper"
              }`}
            >
              {m}
            </button>
          ))}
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

      {!replay && !error && (
        <p className="font-mono text-xs text-paper/50">Loading replay steps...</p>
      )}

      {replay && filteredSteps.length === 0 && (
        <div className="rounded-sm border border-paper/10 bg-[#0B0E17] p-8 text-center font-body text-sm text-paper/60">
          No replay steps recorded for this filter.
        </div>
      )}

      {replay && currentStep && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left: Step List */}
          <aside className="lg:col-span-4 flex flex-col gap-2">
            {filteredSteps.map((step, idx) => {
              const active = idx === safeIndex;
              const meta = KIND_META[step.kind] ?? KIND_META.outcome;
              return (
                <button
                  key={`${step.kind}-${step.mode ?? "shared"}-${idx}`}
                  type="button"
                  onClick={() => setActiveIndex(idx)}
                  className={`text-left rounded-sm border p-3.5 transition-colors ${
                    active
                      ? "border-amber/70 bg-[#121622]"
                      : "border-paper/10 bg-[#0B0E17] hover:border-paper/25"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[10px] text-paper/45">
                      STEP {String(idx + 1).padStart(2, "0")}
                    </span>
                    {modeBadge(step.mode)}
                  </div>
                  <div className="mt-1.5 font-display text-sm font-medium text-paper">
                    {step.title}
                  </div>
                  <div className="mt-1 font-mono text-[10px] uppercase tracking-wider text-paper/50">
                    {meta.label}
                  </div>
                </button>
              );
            })}
          </aside>

          {/* Right: Active Step Detail */}
          <section className="lg:col-span-8 rounded-sm border border-paper/12 bg-[#0B0E17] p-6 flex flex-col gap-5 self-start">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-paper/10 pb-4">
              <div className="flex items-center gap-2.5 flex-wrap">
                <span
                  className={`rounded-sm border px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider ${
                    (KIND_META[currentStep.kind] ?? KIND_META.outcome).badge
                  }`}
                >
                  {(KIND_META[currentStep.kind] ?? KIND_META.outcome).label}
                </span>
                {modeBadge(currentStep.mode)}
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setActiveIndex((i) => Math.max(0, i - 1))}
                  disabled={safeIndex === 0}
                  className="font-mono text-xs uppercase px-3 py-1.5 rounded-sm border border-paper/20 text-paper/80 hover:border-amber hover:text-amber disabled:opacity-35"
                >
                  ← Prev
                </button>
                <span className="font-mono text-xs text-paper/50 px-1">
                  {safeIndex + 1} / {filteredSteps.length}
                </span>
                <button
                  type="button"
                  onClick={() =>
                    setActiveIndex((i) => Math.min(filteredSteps.length - 1, i + 1))
                  }
                  disabled={safeIndex >= filteredSteps.length - 1}
                  className="font-mono text-xs uppercase px-3 py-1.5 rounded-sm border border-paper/20 text-paper/80 hover:border-amber hover:text-amber disabled:opacity-35"
                >
                  Next →
                </button>
              </div>
            </div>

            <AnimatePresence mode="wait">
              <motion.div
                key={`${safeIndex}-${modeFilter}`}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.2 }}
                className="flex flex-col gap-4"
              >
                <h2 className="font-display text-xl font-medium text-paper">
                  {currentStep.title}
                </h2>
                {renderDataPlainText(currentStep.data ?? {})}
              </motion.div>
            </AnimatePresence>
          </section>
        </div>
      )}
    </main>
  );
}