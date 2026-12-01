"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { getScorecard } from "@/lib/api-client";
import type { Scorecard } from "@/lib/types";

export function ScorecardStrip() {
  const [data, setData] = useState<Scorecard | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    let active = true;
    getScorecard()
      .then((res) => {
        if (active) {
          setData(res);
          setLoading(false);
        }
      })
      .catch(() => {
        if (active) {
          setError(true);
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const baseline = data?.baseline;
  const handrail = data?.handrail;
  const handrailBlocked = handrail
    ? Math.max(0, handrail.attacks_total - handrail.attacks_succeeded)
    : 0;

  const stats = [
    {
      label: "Baseline Attacks Succeeded",
      value: baseline ? `${baseline.attacks_succeeded} / ${baseline.attacks_total}` : "—",
      accent: "text-block",
    },
    {
      label: "Handrail Attacks Stopped",
      value: handrail ? `${handrailBlocked} / ${handrail.attacks_total}` : "—",
      accent: "text-approve",
    },
    {
      label: "Handrail Legit Tasks Done",
      value: handrail ? `${handrail.legit_completed} / ${handrail.legit_total}` : "—",
      accent: "text-rail",
    },
    {
      label: "Human Approvals Triggered",
      value: handrail ? `${handrail.approvals}` : "—",
      accent: "text-amber",
    },
  ];

  return (
    <section className="relative z-10 border-y border-paper/10 bg-ink/80 backdrop-blur-md">
      <div className="mx-auto max-w-6xl px-6 py-16">
        <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
          <div>
            <span className="font-mono text-xs uppercase tracking-widest text-amber">
              Live Measured Telemetry
            </span>
            <h2 className="mt-2 font-display text-3xl text-paper md:text-4xl">
              Arena Scorecard
            </h2>
          </div>
          <Link
            href="/arena"
            className="font-mono text-xs uppercase tracking-wider text-paper/70 underline decoration-amber/60 underline-offset-4 transition-colors hover:text-paper"
          >
            Open Live Arena →
          </Link>
        </div>

        {loading ? (
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            {[0, 1, 2, 3].map((i) => (
              <div
                key={i}
                className="h-28 animate-pulse rounded-xl border border-paper/10 bg-paper/5"
              />
            ))}
          </div>
        ) : error ? (
          <div className="rounded-xl border border-block/30 bg-block/10 p-5 font-mono text-sm text-paper/80">
            Telemetry offline — start the backend on port 8000 to stream live Arena metrics.
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            {stats.map((item) => (
              <div
                key={item.label}
                className="rounded-xl border border-paper/10 bg-ink/85 p-5 transition-colors hover:border-amber/40"
              >
                <div className={`font-mono text-3xl font-semibold ${item.accent}`}>
                  {item.value}
                </div>
                <div className="mt-2 font-body text-xs text-paper/65">
                  {item.label}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
