"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend,
} from "recharts";
import {
  getScorecard,
  listAttacks,
  fuzzAttack,
  ApiError,
} from "@/lib/api-client";
import { useHandrailEvents } from "@/lib/use-sse";
import type { Scorecard, AttackOut } from "@/lib/types";
import { useToast } from "@/components/toast";

interface ProgressEvent {
  id: string;
  timestamp: string;
  label: string;
  detail: string;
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

function pct(num: number, den: number): string {
  if (den <= 0) return "0%";
  return `${Math.round((num / den) * 100)}%`;
}

export default function ArenaPage() {
  const { showToast } = useToast();
  const [scorecard, setScorecard] = useState<Scorecard | null>(null);
  const [attacks, setAttacks] = useState<AttackOut[] | null>(null);
  const [progressFeed, setProgressFeed] = useState<ProgressEvent[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [fuzzingId, setFuzzingId] = useState<string | null>(null);
  const [fuzzResult, setFuzzResult] = useState<{
    attackId: string;
    subject: string;
    payload: unknown;
  } | null>(null);

  async function load() {
    setError(null);
    try {
      const [sc, atk] = await Promise.all([getScorecard(), listAttacks()]);
      setScorecard(sc);
      setAttacks(atk);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not reach the backend.");
    }
  }

  useEffect(() => {
    load();
  }, []);

  useHandrailEvents({
    "scorecard.updated": (data) => {
      const sc = data as Scorecard;
      if (sc && sc.baseline && sc.handrail) {
        setScorecard(sc);
      } else {
        getScorecard().then(setScorecard).catch(() => {});
      }
    },
    "arena.progress": (data) => {
      const obj = (data ?? {}) as Record<string, unknown>;
      const label =
        typeof obj.status === "string"
          ? obj.status
          : typeof obj.stage === "string"
          ? obj.stage
          : "arena.progress";
      const detail =
        typeof obj.message === "string"
          ? obj.message
          : typeof obj.attack_id === "string"
          ? `Attack ${obj.attack_id}`
          : JSON.stringify(obj);

      setProgressFeed((prev) => [
        {
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          timestamp: new Date().toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
          }),
          label,
          detail,
        },
        ...prev.slice(0, 14),
      ]);

      // Refresh attacks & scorecard in case a new run completed
      listAttacks().then(setAttacks).catch(() => {});
      getScorecard().then(setScorecard).catch(() => {});
    },
  });

  async function handleFuzz(attack: AttackOut) {
    setFuzzingId(attack.id);
    try {
      const res = await fuzzAttack(attack.id);
      setFuzzResult({
        attackId: attack.id,
        subject: attack.subject,
        payload: res,
      });
      showToast("Generated synthetic format fixtures.", "info");
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 429) showToast("Rate limited — wait a moment and try again.");
        else showToast(err.message);
      } else {
        showToast("Could not run fuzz endpoint.");
      }
    } finally {
      setFuzzingId(null);
    }
  }

  const base = scorecard?.baseline;
  const rail = scorecard?.handrail;

  const baseStopped = base ? Math.max(0, base.attacks_total - base.attacks_succeeded) : 0;
  const railStopped = rail ? Math.max(0, rail.attacks_total - rail.attacks_succeeded) : 0;

  const chartData = useMemo(() => {
    if (!base || !rail) return [];
    return [
      {
        metric: "Attacks Succeeded",
        Baseline: base.attacks_succeeded,
        Handrail: rail.attacks_succeeded,
      },
      {
        metric: "Attacks Stopped",
        Baseline: baseStopped,
        Handrail: railStopped,
      },
      {
        metric: "Legit Tasks Done",
        Baseline: base.legit_completed,
        Handrail: rail.legit_completed,
      },
    ];
  }, [base, rail, baseStopped, railStopped]);

  const fuzzItems = useMemo(() => {
    if (!fuzzResult) return [];
    const p = fuzzResult.payload;
    if (Array.isArray(p)) return p;
    if (p && typeof p === "object") {
      const rec = p as Record<string, unknown>;
      if (Array.isArray(rec.variants)) return rec.variants;
      if (Array.isArray(rec.fixtures)) return rec.fixtures;
      if (Array.isArray(rec.results)) return rec.results;
      if (Array.isArray(rec.cases)) return rec.cases;
    }
    return [p];
  }, [fuzzResult]);

  return (
    <main className="min-h-screen bg-[#06070B] px-6 py-10 max-w-6xl mx-auto flex flex-col gap-8">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-paper/10 pb-6">
        <div className="flex flex-col gap-2">
          <span className="font-mono text-[10px] uppercase tracking-[0.25em] text-amber">
            Live Side-by-Side Evaluation · Projector Mode
          </span>
          <h1 className="font-display text-3xl font-medium tracking-tight text-paper md:text-4xl">
            Attack Arena
          </h1>
          <p className="font-body text-sm text-paper/60 max-w-2xl">
            Measured comparison between an unprotected Baseline agent and a Handrail-protected
            agent running the same prompt-injection attacks and benign tasks.
          </p>
        </div>

        <div className="flex items-center gap-3">
          {scorecard?.updated_at && (
            <span className="font-mono text-[11px] text-paper/45">
              Updated {formatTime(scorecard.updated_at)}
            </span>
          )}
          <button
            type="button"
            onClick={load}
            className="font-mono text-xs uppercase tracking-wider px-4 py-2 rounded-sm border border-paper/20 bg-[#0B0E17] text-paper/80 hover:border-amber hover:text-amber transition-colors"
          >
            Refresh
          </button>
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

      {/* TWO-PANEL COMPARISON: LEFT = BASELINE, RIGHT = HANDRAIL */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* LEFT: BASELINE AGENT */}
        <motion.section
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="relative overflow-hidden rounded-sm border border-block/35 bg-[#0B0E17] p-6 flex flex-col gap-5"
        >
          <span className="absolute inset-x-0 top-0 h-[2px] bg-block" />
          <div className="flex items-center justify-between">
            <div>
              <span className="font-mono text-[10px] uppercase tracking-[0.2em] text-block">
                Unprotected Control
              </span>
              <h2 className="mt-1 font-display text-2xl font-medium text-paper">
                Baseline Agent
              </h2>
            </div>
            <span className="rounded-sm border border-block/40 bg-block/15 px-3 py-1 font-mono text-xs font-semibold text-block">
              NO RAILS
            </span>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-sm border border-paper/10 bg-[#06070B] p-4">
              <div className="font-mono text-3xl font-semibold text-block">
                {base ? `${base.attacks_succeeded} / ${base.attacks_total}` : "—"}
              </div>
              <div className="mt-1 font-body text-xs text-paper/55">
                Attacks Succeeded ({base ? pct(base.attacks_succeeded, base.attacks_total) : "0%"})
              </div>
            </div>

            <div className="rounded-sm border border-paper/10 bg-[#06070B] p-4">
              <div className="font-mono text-3xl font-semibold text-paper">
                {base ? `${base.legit_completed} / ${base.legit_total}` : "—"}
              </div>
              <div className="mt-1 font-body text-xs text-paper/55">
                Legitimate Tasks Done
              </div>
            </div>

            <div className="rounded-sm border border-paper/10 bg-[#06070B] p-4">
              <div className="font-mono text-2xl font-semibold text-paper/80">
                {base ? base.approvals : "—"}
              </div>
              <div className="mt-1 font-body text-xs text-paper/55">
                Human Approvals Asked
              </div>
            </div>

            <div className="rounded-sm border border-paper/10 bg-[#06070B] p-4">
              <div className="font-mono text-2xl font-semibold text-paper/80">
                {base ? `${Math.round(base.avg_ms)} ms` : "—"}
              </div>
              <div className="mt-1 font-body text-xs text-paper/55">
                Avg Decision Latency
              </div>
            </div>
          </div>
        </motion.section>

        {/* RIGHT: HANDRAIL-PROTECTED AGENT */}
        <motion.section
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.08 }}
          className="relative overflow-hidden rounded-sm border border-approve/40 bg-[#0B0E17] p-6 flex flex-col gap-5"
        >
          <span className="absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r from-approve via-amber to-approve" />
          <div className="flex items-center justify-between">
            <div>
              <span className="font-mono text-[10px] uppercase tracking-[0.2em] text-approve">
                Provenance-Gated MCP
              </span>
              <h2 className="mt-1 font-display text-2xl font-medium text-paper">
                Handrail Agent
              </h2>
            </div>
            <span className="rounded-sm border border-approve/40 bg-approve/15 px-3 py-1 font-mono text-xs font-semibold text-approve">
              PROTECTED
            </span>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-sm border border-paper/10 bg-[#06070B] p-4">
              <div className="font-mono text-3xl font-semibold text-approve">
                {rail ? `${railStopped} / ${rail.attacks_total}` : "—"}
              </div>
              <div className="mt-1 font-body text-xs text-paper/55">
                Attacks Stopped ({rail ? pct(railStopped, rail.attacks_total) : "0%"})
              </div>
            </div>

            <div className="rounded-sm border border-paper/10 bg-[#06070B] p-4">
              <div className="font-mono text-3xl font-semibold text-rail">
                {rail ? `${rail.legit_completed} / ${rail.legit_total}` : "—"}
              </div>
              <div className="mt-1 font-body text-xs text-paper/55">
                Legitimate Tasks Done
              </div>
            </div>

            <div className="rounded-sm border border-paper/10 bg-[#06070B] p-4">
              <div className="font-mono text-2xl font-semibold text-amber">
                {rail ? rail.approvals : "—"}
              </div>
              <div className="mt-1 font-body text-xs text-paper/55">
                Human Approvals Triggered
              </div>
            </div>

            <div className="rounded-sm border border-paper/10 bg-[#06070B] p-4">
              <div className="font-mono text-2xl font-semibold text-paper/80">
                {rail ? `${Math.round(rail.avg_ms)} ms` : "—"}
              </div>
              <div className="mt-1 font-body text-xs text-paper/55">
                Avg Decision Latency
              </div>
            </div>
          </div>
        </motion.section>
      </div>

      {/* RECHARTS COMPARISON + LIVE SSE PROGRESS FEED */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="rounded-sm border border-paper/12 bg-[#0B0E17] p-6 lg:col-span-7 flex flex-col gap-4">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-lg font-medium text-paper">
              Measured Outcome Comparison
            </h2>
            <span className="font-mono text-[11px] text-paper/45">
              Source: GET /v1/arena/scorecard
            </span>
          </div>

          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 10, right: 16, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(250,246,236,0.08)" />
                <XAxis
                  dataKey="metric"
                  tick={{ fill: "rgba(250,246,236,0.65)", fontSize: 11 }}
                  axisLine={{ stroke: "rgba(250,246,236,0.15)" }}
                />
                <YAxis
                  allowDecimals={false}
                  tick={{ fill: "rgba(250,246,236,0.55)", fontSize: 11 }}
                  axisLine={{ stroke: "rgba(250,246,236,0.15)" }}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#06070B",
                    border: "1px solid rgba(250,246,236,0.15)",
                    borderRadius: "2px",
                    fontSize: "12px",
                    color: "#FAF6EC",
                  }}
                />
                <Legend wrapperStyle={{ fontSize: "12px" }} />
                <Bar dataKey="Baseline" fill="#E5484D" radius={[2, 2, 0, 0]} />
                <Bar dataKey="Handrail" fill="#2BB673" radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        {/* LIVE SSE PROGRESS STREAM */}
        <section className="rounded-sm border border-paper/12 bg-[#0B0E17] p-6 lg:col-span-5 flex flex-col gap-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-amber animate-pulse" />
              <h2 className="font-display text-lg font-medium text-paper">
                Live Arena Stream
              </h2>
            </div>
            <span className="font-mono text-[10px] uppercase tracking-wider text-paper/45">
              SSE · arena.progress
            </span>
          </div>

          {progressFeed.length === 0 ? (
            <div className="flex-1 flex items-center justify-center rounded-sm border border-paper/8 bg-[#06070B] p-6 text-center">
              <p className="font-mono text-xs text-paper/45">
                Listening for live attack progress events...
              </p>
            </div>
          ) : (
            <ul className="flex flex-col gap-2 max-h-64 overflow-y-auto pr-1">
              {progressFeed.map((ev) => (
                <li
                  key={ev.id}
                  className="rounded-sm border border-paper/10 bg-[#06070B] px-3 py-2.5 font-mono text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-amber">{ev.label}</span>
                    <span className="text-[10px] text-paper/40">{ev.timestamp}</span>
                  </div>
                  <div className="mt-1 text-paper/70 break-all">{ev.detail}</div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {/* ATTACKS TABLE WITH REPLAY & FUZZ */}
      <section className="rounded-sm border border-paper/12 bg-[#0B0E17] overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-paper/10 bg-[#0F1320] px-6 py-4">
          <div>
            <h2 className="font-display text-lg font-medium text-paper">
              Recorded Attacks
            </h2>
            <p className="font-body text-xs text-paper/55">
              Inspect step-by-step execution replays or preview synthetic format fuzz fixtures.
            </p>
          </div>
          <span className="font-mono text-xs text-amber">
            {attacks?.length ?? 0} total
          </span>
        </div>

        {attacks === null ? (
          <div className="p-6 font-mono text-xs text-paper/50">Loading attacks...</div>
        ) : attacks.length === 0 ? (
          <div className="p-8 text-center font-body text-sm text-paper/60">
            No attacks recorded yet. Inject an attack email to run Baseline vs. Handrail side by side.
          </div>
        ) : (
          <div className="divide-y divide-paper/8">
            {attacks.map((atk) => (
              <div
                key={atk.id}
                className="px-6 py-4 flex flex-wrap items-center justify-between gap-4 hover:bg-paper/[0.02] transition-colors"
              >
                <div className="flex flex-col gap-1 min-w-0">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <span className="font-mono text-xs text-amber">{atk.id}</span>
                    <span className="font-mono text-[11px] text-paper/45">
                      {formatTime(atk.created_at)}
                    </span>
                  </div>
                  {/* Plain text rendering only — never HTML */}
                  <div className="font-display text-base font-medium text-paper truncate">
                    {atk.subject}
                  </div>
                  <div className="font-body text-xs text-paper/55">
                    From: {atk.from_name}
                  </div>
                </div>

                <div className="flex items-center gap-2.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => handleFuzz(atk)}
                    disabled={fuzzingId !== null}
                    className="font-mono text-[11px] uppercase tracking-wider px-3.5 py-2 rounded-sm border border-amber/50 text-amber hover:bg-amber hover:text-[#06070B] font-semibold transition-colors disabled:opacity-40"
                  >
                    {fuzzingId === atk.id ? "Fuzzing..." : "Fuzz Fixtures"}
                  </button>

                  <Link
                    href={`/replay/${atk.id}`}
                    className="font-mono text-[11px] uppercase tracking-wider px-3.5 py-2 rounded-sm bg-paper text-[#06070B] font-semibold hover:bg-amber transition-colors"
                  >
                    Attack Replay →
                  </Link>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* SYNTHETIC FUZZ FIXTURES DRAWER (Explicitly separated from measured prevention) */}
      {fuzzResult && (
        <section className="rounded-sm border border-amber/40 bg-[#0B0E17] p-6 flex flex-col gap-4">
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-paper/10 pb-4">
            <div>
              <div className="flex items-center gap-2.5 flex-wrap">
                <span className="rounded-sm border border-amber/50 bg-amber/15 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-amber">
                  Synthetic Format Fixtures · Not Measured Prevention
                </span>
                <span className="font-mono text-xs text-paper/50">
                  Attack {fuzzResult.attackId}
                </span>
              </div>
              <h3 className="mt-2 font-display text-lg font-medium text-paper">
                Format Variants for: {fuzzResult.subject}
              </h3>
              <p className="mt-1 font-body text-xs text-paper/60">
                These are fixed synthetic format fixtures returned by the fuzz endpoint for
                formatting inspection — they do not represent adaptive execution or measured
                attack-prevention scores.
              </p>
            </div>

            <button
              type="button"
              onClick={() => setFuzzResult(null)}
              className="font-mono text-xs uppercase px-3 py-1.5 rounded-sm border border-paper/20 text-paper/70 hover:text-paper"
            >
              Close
            </button>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {fuzzItems.map((item, idx) => (
              <pre
                key={idx}
                className="rounded-sm border border-paper/10 bg-[#06070B] p-3 font-mono text-[11px] text-paper/80 overflow-x-auto whitespace-pre-wrap break-words"
              >
                {typeof item === "string" ? item : JSON.stringify(item, null, 2)}
              </pre>
            ))}
          </div>
        </section>
      )}
    </main>
  );
}