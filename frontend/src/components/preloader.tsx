"use client";

import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";

const SESSION_KEY = "handrail:intro-seen";
const MIN_MS = 1800; // minimum cinematic duration
const MAX_MS = 3200; // hard cap so a failed request never blocks the app

type Phase = "pending" | "show" | "done";

export function Preloader() {
  const [phase, setPhase] = useState<Phase>("pending");
  const [count, setCount] = useState(0);

  useEffect(() => {
    const root = document.documentElement;
    const announce = () => {
      root.dataset.handrailReady = "1";
      window.dispatchEvent(new Event("handrail:ready"));
    };

    let seen = false;
    try {
      seen = window.sessionStorage.getItem(SESSION_KEY) === "1";
    } catch {
      /* storage unavailable: just play the intro */
    }
    if (seen) {
      announce();
      setPhase("done");
      return;
    }

    // Replay: make the landing wait for this intro again.
    delete root.dataset.handrailReady;
    window.scrollTo(0, 0);

    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    setPhase("show");

    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const minMs = reduced ? 500 : MIN_MS;
    let closed = false;
    let cancelled = false;

    const close = () => {
      if (closed || cancelled) return;
      closed = true;
      try {
        window.sessionStorage.setItem(SESSION_KEY, "1");
      } catch {
        /* ignore */
      }
      document.body.style.overflow = prevOverflow;
      announce();
      setPhase("done");
    };

    // Counter (eased, time-based)
    const startedAt = performance.now();
    let raf = 0;
    const tick = (now: number) => {
      const t = Math.min(1, (now - startedAt) / minMs);
      const eased = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
      setCount(Math.round(eased * 100));
      if (t < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);

    // Close when the minimum time has passed AND fonts + initial resources are ready.
    const minTimer = new Promise<void>((res) => window.setTimeout(res, minMs));
    const fontsReady: Promise<unknown> = document.fonts
      ? document.fonts.ready
      : Promise.resolve();
    const pageLoaded = new Promise<void>((res) => {
      if (document.readyState === "complete") res();
      else window.addEventListener("load", () => res(), { once: true });
    });
    Promise.all([minTimer, fontsReady, pageLoaded]).then(close);
    const hardCap = window.setTimeout(close, MAX_MS);

    return () => {
      cancelled = true;
      cancelAnimationFrame(raf);
      window.clearTimeout(hardCap);
      document.body.style.overflow = prevOverflow;
    };
  }, []);

  return (
    <AnimatePresence>
      {phase !== "done" && (
        <motion.div
          key="preloader"
          aria-hidden="true"
          className="fixed inset-0 z-[70]"
          exit={{ opacity: 1, transition: { duration: 1 } }}
        >
          {/* Curtain halves */}
          <motion.div
            className="absolute inset-x-0 top-0 h-1/2 bg-void"
            exit={{ y: "-100%", transition: { duration: 0.9, ease: [0.76, 0, 0.24, 1] } }}
          />
          <motion.div
            className="absolute inset-x-0 bottom-0 h-1/2 bg-void"
            exit={{ y: "100%", transition: { duration: 0.9, ease: [0.76, 0, 0.24, 1] } }}
          />

          {phase === "show" && (
            <motion.div
              className="absolute inset-0 z-10 flex flex-col items-center justify-center"
              exit={{ opacity: 0, transition: { duration: 0.35 } }}
            >
              <div
                aria-hidden="true"
                className="absolute inset-0"
                style={{
                  background:
                    "radial-gradient(40% 32% at 50% 50%, rgba(255,91,20,0.18), transparent 70%)",
                }}
              />
              <div className="relative flex overflow-hidden pb-2">
                {"HANDRAIL".split("").map((ch, i) => (
                  <motion.span
                    key={i}
                    initial={{ y: "110%" }}
                    animate={{ y: "0%" }}
                    transition={{ delay: 0.15 + i * 0.07, duration: 0.8, ease: [0.22, 1, 0.36, 1] }}
                    className="font-display text-[clamp(2.5rem,9vw,7rem)] font-bold leading-none tracking-tight text-paper"
                  >
                    {ch}
                  </motion.span>
                ))}
              </div>

              <div className="relative mt-6 h-px w-[min(60vw,22rem)] overflow-hidden bg-paper/10">
                <div
                  className="h-full bg-gradient-to-r from-rust via-ember to-glow shadow-ember-sm"
                  style={{ width: `${count}%` }}
                />
              </div>

              <div className="relative mt-4 flex w-[min(60vw,22rem)] items-center justify-between font-mono text-[10px] uppercase tracking-[0.3em] text-paper/45">
                <span>Loading interface</span>
                <span className="tabular-nums text-ember">{String(count).padStart(3, "0")}</span>
              </div>
            </motion.div>
          )}
        </motion.div>
      )}
    </AnimatePresence>
  );
}