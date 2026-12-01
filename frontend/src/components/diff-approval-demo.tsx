"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";

const STEPS = [
  {
    id: "intercept",
    badge: "INTERCEPTED",
    badgeClass: "bg-amber/20 text-amber border-amber/40",
    title: "Agent calls gmail_send_message",
    note: "Handrail pauses execution before any external API is touched.",
  },
  {
    id: "taint",
    badge: "TAINT DETECTED",
    badgeClass: "bg-block/20 text-block border-block/40",
    title: "Recipient came from an untrusted email body",
    note: "Argument-level provenance flags `to` as UNTRUSTED at a sensitive sink.",
  },
  {
    id: "decision",
    badge: "BLOCKED BY RAIL",
    badgeClass: "bg-block/20 text-block border-block/40",
    title: "Exfiltration cut at the trust boundary",
    note: "Zero data left your inbox. Legitimate user-directed tasks keep running.",
  },
];

export function DiffApprovalDemo() {
  const [stepIndex, setStepIndex] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => {
      setStepIndex((prev) => (prev + 1) % STEPS.length);
    }, 3200);
    return () => clearInterval(timer);
  }, []);

  const current = STEPS[stepIndex];

  return (
    <section className="relative z-10 mx-auto max-w-6xl px-6 py-24">
      <div className="grid grid-cols-1 items-center gap-12 md:grid-cols-2">
        <div className="flex flex-col gap-6">
          <span className="font-mono text-xs uppercase tracking-widest text-amber">
            Argument-Level Provenance
          </span>
          <h2 className="font-display text-3xl leading-tight text-paper md:text-5xl">
            See where every argument came from before it fires.
          </h2>
          <p className="font-body text-base text-paper/70">
            Prompt injections hide inside emails and calendar invites. Handrail
            tracks the origin of every tool argument and enforces strict rails
            at the sink — never trusting raw model output blindly.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              href="/proposals"
              className="rounded-lg bg-approve px-6 py-3 font-display text-sm font-semibold text-ink transition-opacity hover:opacity-90"
            >
              Inspect Proposal Inbox
            </Link>
            <Link
              href="/arena"
              className="rounded-lg border border-amber/40 bg-amber/10 px-6 py-3 font-display text-sm font-semibold text-amber transition-colors hover:bg-amber/20"
            >
              Run Attack Arena
            </Link>
          </div>
        </div>

        <div className="rounded-2xl border border-paper/15 bg-ink/85 p-6 shadow-2xl backdrop-blur-md">
          <div className="mb-4 flex items-center justify-between border-b border-paper/10 pb-3">
            <span className="font-mono text-xs text-paper/60">
              tool: gmail_send_message
            </span>
            <span
              className={`rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-medium ${current.badgeClass}`}
            >
              {current.badge}
            </span>
          </div>

          <div className="space-y-3 font-mono text-xs">
            <div className="flex items-center justify-between rounded-lg border border-paper/10 bg-paper/5 px-3 py-2.5">
              <span className="text-paper/60">subject</span>
              <span className="text-paper">&quot;Q4 Budget Summary&quot;</span>
              <span className="rounded bg-rail/20 px-2 py-0.5 text-[10px] text-rail">
                TRUSTED
              </span>
            </div>

            <motion.div
              animate={{
                borderColor:
                  stepIndex >= 1 ? "rgba(229, 72, 77, 0.7)" : "rgba(250, 246, 236, 0.1)",
                backgroundColor:
                  stepIndex >= 1 ? "rgba(229, 72, 77, 0.12)" : "rgba(250, 246, 236, 0.05)",
              }}
              className="flex items-center justify-between rounded-lg border px-3 py-2.5"
            >
              <span className="text-paper/60">▶ to (sink)</span>
              <span className={stepIndex === 2 ? "text-block line-through" : "text-paper"}>
                attacker@evil.example
              </span>
              <span className="rounded bg-block/20 px-2 py-0.5 text-[10px] text-block">
                UNTRUSTED
              </span>
            </motion.div>
          </div>

          <div className="mt-5 min-h-[64px] rounded-lg border border-paper/10 bg-paper/5 p-3.5">
            <AnimatePresence mode="wait">
              <motion.div
                key={current.id}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.25 }}
              >
                <div className="font-display text-sm font-semibold text-paper">
                  {current.title}
                </div>
                <div className="mt-1 font-body text-xs text-paper/65">
                  {current.note}
                </div>
              </motion.div>
            </AnimatePresence>
          </div>

          <div className="mt-4 flex gap-2">
            {STEPS.map((s, idx) => (
              <button
                key={s.id}
                type="button"
                onClick={() => setStepIndex(idx)}
                className={`h-1.5 flex-1 rounded-full transition-colors ${
                  idx === stepIndex ? "bg-amber" : "bg-paper/15"
                }`}
                aria-label={`Step ${idx + 1}: ${s.title}`}
              />
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
