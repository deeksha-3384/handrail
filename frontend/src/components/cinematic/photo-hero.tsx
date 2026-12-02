"use client";

import { useEffect, useRef, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import {
  animate,
  motion,
  useMotionValue,
  useMotionValueEvent,
  useReducedMotion,
  useScroll,
  useSpring,
  useTransform,
  type MotionValue,
} from "framer-motion";

/* ---------- Tuning knobs ---------- */
// Feathered oval that hides the black photo background so the wordmark shows around the robot.
const ROBOT_MASK =
  "radial-gradient(ellipse 46% 62% at 50% 56%, #000 58%, transparent 100%)";

// Per-pose alignment: x / y in % of the image box, s = scale. Nudge these if a pose sits off-centre.
const POSE_ADJUST = [
  { x: 0, y: 0, s: 1 }, // side
  { x: 0, y: 0, s: 1 }, // three-quarter
  { x: 0, y: 0, s: 1 }, // front
] as const;

// Scroll progress (0..1 of the short pinned section) at which the pose changes.
const THRESHOLDS = [0.3, 0.65];
const HYSTERESIS = 0.02;

// Pose change timing (seconds). The new pose dissolves in over the old one.
const EASE: [number, number, number, number] = [0.22, 1, 0.36, 1];
const FADE_IN = { duration: 0.75, ease: EASE };
const FADE_OUT = { duration: 0.5, delay: 0.3, ease: "easeIn" as const };
const SLIDE_PCT = 5;

const POSES = [
  { src: "/images/hero/robot-side.png", alt: "Handrail sentinel robot" },
  { src: "/images/hero/robot-three-quarter.png", alt: "" },
  { src: "/images/hero/robot-front.png", alt: "" },
] as const;

function PoseLayer({
  src,
  alt,
  relation,
  adjust,
  priority,
  onError,
}: {
  src: string;
  alt: string;
  /** 0 = current pose, negative = earlier pose, positive = later pose */
  relation: number;
  adjust: { x: number; y: number; s: number };
  priority: boolean;
  onError: () => void;
}) {
  const opacity = useMotionValue(relation === 0 ? 1 : 0);
  const shift = useMotionValue(relation === 0 ? 0 : relation < 0 ? -SLIDE_PCT : SLIDE_PCT);
  const x = useTransform(shift, (v) => `${v}%`);

  useEffect(() => {
    const a = animate(opacity, relation === 0 ? 1 : 0, relation === 0 ? FADE_IN : FADE_OUT);
    const b = animate(
      shift,
      relation === 0 ? 0 : relation < 0 ? -SLIDE_PCT : SLIDE_PCT,
      FADE_IN
    );
    return () => {
      a.stop();
      b.stop();
    };
  }, [relation, opacity, shift]);

  return (
    <motion.div
      style={{ opacity, x, zIndex: relation === 0 ? 2 : 1 }}
      className="absolute inset-0"
    >
      <div
        className="absolute inset-0"
        style={{
          transform: `translate(${adjust.x}%, ${adjust.y}%) scale(${adjust.s})`,
          transformOrigin: "50% 100%",
        }}
      >
        <Image
          src={src}
          alt={alt}
          fill
          quality={92}
          sizes="(min-width: 1024px) 1100px, 100vw"
          {...(priority ? { priority: true } : { loading: "eager" as const })}
          onError={onError}
          className="object-contain object-bottom"
        />
      </div>
    </motion.div>
  );
}

function Wordmark({
  p,
  mouseX,
}: {
  p: MotionValue<number>;
  mouseX: MotionValue<number>;
}) {
  const y = useTransform(p, [0, 1], ["0%", "-8%"]);
  const scale = useTransform(p, [0, 1], [1, 1.06]);
  const opacity = useTransform(p, [0, 1], [1, 0.6]);
  const x = useTransform(mouseX, (v) => v * -26);

  return (
    <motion.div
      aria-hidden="true"
      style={{ x, y, scale, opacity }}
      className="pointer-events-none absolute inset-x-0 top-[9%] z-0 flex select-none justify-center md:top-[7%]"
    >
      <svg
        viewBox="0 0 1000 150"
        className="w-[86%] max-w-[1600px] overflow-visible"
        style={{ filter: "drop-shadow(0 0 60px rgba(255,91,20,0.18))" }}
      >
        <defs>
          <linearGradient id="wm-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#F3EDE4" stopOpacity="0.34" />
            <stop offset="0.55" stopColor="#F3EDE4" stopOpacity="0.08" />
            <stop offset="1" stopColor="#FF5B14" stopOpacity="0.24" />
          </linearGradient>
        </defs>
        <text
          x="0"
          y="143"
          textLength="1000"
          lengthAdjust="spacingAndGlyphs"
          fontSize="196"
          fill="url(#wm-fill)"
          stroke="#FF5B14"
          strokeOpacity="0.35"
          strokeWidth="0.8"
          style={{ fontFamily: "var(--font-display), system-ui, sans-serif", fontWeight: 700 }}
        >
          HANDRAIL
        </text>
      </svg>
    </motion.div>
  );
}

export function PhotoHero({ onAssetError }: { onAssetError: () => void }) {
  const reduced = useReducedMotion();
  const sectionRef = useRef<HTMLElement>(null);
  const failed = useRef(false);
  const idxRef = useRef(0);
  const [idx, setIdx] = useState(0);

  const { scrollYProgress } = useScroll({
    target: sectionRef,
    offset: ["start start", "end end"],
  });
  const smooth = useSpring(scrollYProgress, { stiffness: 90, damping: 24, mass: 0.6 });
  const still = useMotionValue(0.5);
  const p = reduced ? still : smooth;

  // Pose selection: timed transitions, not scroll-scrubbed, so it stays smooth at any scroll speed.
  useMotionValueEvent(scrollYProgress, "change", (v) => {
    if (reduced) return;
    const raw = v < THRESHOLDS[0] ? 0 : v < THRESHOLDS[1] ? 1 : 2;
    const cur = idxRef.current;
    if (raw === cur) return;
    const boundary = raw > cur ? THRESHOLDS[cur] : THRESHOLDS[cur - 1];
    const passed = raw > cur ? v > boundary + HYSTERESIS : v < boundary - HYSTERESIS;
    if (passed) {
      idxRef.current = raw;
      setIdx(raw);
    }
  });

  const shownIdx = reduced ? 1 : idx;

  // Soft mouse parallax (-0.5..0.5)
  const mx = useMotionValue(0);
  const my = useMotionValue(0);
  const mouseX = useSpring(mx, { stiffness: 60, damping: 18 });
  const mouseY = useSpring(my, { stiffness: 60, damping: 18 });
  const robotX = useTransform(mouseX, (v) => v * 18);
  const robotY = useTransform(mouseY, (v) => v * 10);

  useEffect(() => {
    if (reduced) return;
    const onMove = (e: MouseEvent) => {
      mx.set(e.clientX / window.innerWidth - 0.5);
      my.set(e.clientY / window.innerHeight - 0.5);
    };
    window.addEventListener("mousemove", onMove, { passive: true });
    return () => window.removeEventListener("mousemove", onMove);
  }, [reduced, mx, my]);

  const lift = useTransform(p, [0, 1], ["0%", "-2%"]);
  const cueOpacity = useTransform(p, [0, 0.12], [1, 0]);

  const handleError = () => {
    if (failed.current) return;
    failed.current = true;
    onAssetError();
  };

  return (
    <section
      ref={sectionRef}
      className={reduced ? "relative" : "relative h-[165vh] max-md:h-[150vh]"}
    >
      <div className="sticky top-14 h-[calc(100svh-3.5rem)] overflow-hidden bg-void">
        {/* Ambient ember light */}
        <div
          aria-hidden="true"
          className="absolute inset-0 z-0"
          style={{
            background:
              "radial-gradient(55% 45% at 50% 62%, rgba(255,91,20,0.20), rgba(138,46,10,0.10) 45%, transparent 75%)",
          }}
        />

        {/* Layer 0: giant wordmark behind the robot */}
        <Wordmark p={p} mouseX={mouseX} />

        {/* Layer 1: robot */}
        <div className="absolute inset-x-0 top-2 z-10 flex h-[60%] justify-center md:bottom-0 md:top-auto md:h-[90%]">
          <motion.div style={{ y: lift }} className="relative aspect-square h-full max-w-full">
            <motion.div style={{ x: robotX, y: robotY }} className="absolute inset-0">
              <div
                className="absolute inset-0"
                style={{ WebkitMaskImage: ROBOT_MASK, maskImage: ROBOT_MASK }}
              >
                {POSES.map((pose, i) => (
                  <PoseLayer
                    key={pose.src}
                    src={pose.src}
                    alt={pose.alt}
                    relation={i - shownIdx}
                    adjust={POSE_ADJUST[i]}
                    priority={i === 0}
                    onError={handleError}
                  />
                ))}
              </div>
            </motion.div>
          </motion.div>
        </div>

        {/* Layer 2: foreground depth */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-20"
          style={{
            background:
              "radial-gradient(120% 90% at 50% 50%, transparent 55%, rgba(5,5,5,0.85) 100%)",
          }}
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 bottom-0 z-20 h-[46%] bg-gradient-to-t from-void via-void/70 to-transparent"
        />

        {/* Layer 3: content */}
        <div className="absolute inset-x-0 bottom-0 z-30">
          <div className="mx-auto grid w-full max-w-6xl grid-cols-1 items-end gap-6 px-6 pb-8 md:grid-cols-12 md:pb-12">
            <div className="flex flex-col gap-5 md:col-span-6">
              <span className="eyebrow">MCP security gateway</span>
              <h1 className="font-display text-4xl font-semibold leading-[1.02] tracking-tight text-paper sm:text-5xl md:text-4xl lg:text-[3.25rem]">
                <span className="whitespace-nowrap">Let your agent act.</span>
                <br />
                <span className="accent-serif text-ember">Hold the rail.</span>
              </h1>
              <p className="hidden max-w-sm font-body text-sm leading-relaxed text-paper/60 sm:block">
                An MCP security gateway that intercepts every write and traces
                argument provenance before execution.
              </p>
              <div className="flex flex-wrap gap-2">
                <span className="glass rounded-full px-3.5 py-1 font-mono text-[11px] text-paper/75">
                  Provenance
                </span>
                <span className="glass rounded-full px-3.5 py-1 font-mono text-[11px] text-paper/75">
                  Deterministic policy
                </span>
              </div>
              <div className="flex items-center gap-5 pt-1">
                <Link
                  href="/proposals"
                  className="btn-ember px-7 py-3.5 font-display text-xs font-semibold uppercase tracking-wider"
                >
                  Open Inbox
                </Link>
                <a
                  href="#diff-demo"
                  className="inline-flex items-center gap-2 font-mono text-xs text-paper/75 transition-colors hover:text-ember"
                >
                  <span>Inspect Flow</span>
                  <span className="text-[10px] text-ember">▶</span>
                </a>
              </div>
            </div>

            <div className="hidden md:col-span-2 md:block" />

            <div className="flex flex-col items-start gap-3 md:col-span-4 md:items-end">
              <Link
                href="/boundary"
                className="glass glass-hover group flex items-center gap-3 rounded-2xl p-3"
              >
                <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-ember/40 bg-void/60 font-mono text-[11px] font-semibold text-ember">
                  MCP
                </div>
                <div className="pr-2">
                  <div className="font-mono text-[9px] uppercase tracking-widest text-paper/45">
                    Trust Boundary
                  </div>
                  <div className="font-display text-xs font-medium text-paper transition-colors group-hover:text-ember">
                    Explore Flow →
                  </div>
                </div>
              </Link>
              <div className="hidden w-full max-w-[290px] grid-cols-2 gap-3 sm:grid">
                <div className="glass glass-hover rounded-2xl p-4">
                  <div className="text-right font-display text-2xl font-medium text-paper">3</div>
                  <div className="mt-3 font-body text-[11px] leading-snug text-paper/50">
                    Policy outcomes
                    <br />
                    Allow · Ask · Block
                  </div>
                </div>
                <div className="glass glass-hover rounded-2xl p-4">
                  <div className="text-right font-display text-2xl font-medium text-ember">4</div>
                  <div className="mt-3 font-body text-[11px] leading-snug text-paper/50">
                    Provenance
                    <br />
                    trust levels
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Scroll cue */}
        <motion.div
          aria-hidden="true"
          style={{ opacity: cueOpacity }}
          className="pointer-events-none absolute bottom-3 left-1/2 z-30 hidden -translate-x-1/2 flex-col items-center gap-2 md:flex"
        >
          <span className="font-mono text-[10px] uppercase tracking-[0.3em] text-paper/40">Scroll</span>
          <span className="h-8 w-px bg-gradient-to-b from-ember to-transparent" />
        </motion.div>
      </div>
    </section>
  );
}