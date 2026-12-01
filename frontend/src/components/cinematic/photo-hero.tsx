"use client";

import { useRef } from "react";
import Image from "next/image";
import Link from "next/link";
import {
  motion,
  useMotionTemplate,
  useMotionValue,
  useReducedMotion,
  useScroll,
  useSpring,
  useTransform,
  type MotionValue,
} from "framer-motion";

/* ---------- Tuning knobs ---------- */
// Feathered oval that hides the black photo background so the giant wordmark shows around the robot.
const ROBOT_MASK =
  "radial-gradient(ellipse 46% 62% at 50% 56%, #000 58%, transparent 100%)";
const BLUR_MAX = 6; // px of motion blur at the middle of each pose change
const DIP_MIN = 0.7; // brightness dip at the middle of each pose change

const POSES = [
  { src: "/images/hero/robot-side.png", alt: "Handrail sentinel robot" },
  { src: "/images/hero/robot-three-quarter.png", alt: "" },
  { src: "/images/hero/robot-front.png", alt: "" },
] as const;

// Scroll progress (0..1) at which each pose change happens.
const T = [0.26, 0.36, 0.46, 0.54, 0.64, 0.74];

function PoseLayer({
  src,
  alt,
  opacity,
  priority,
  onError,
}: {
  src: string;
  alt: string;
  opacity: MotionValue<number>;
  priority: boolean;
  onError: () => void;
}) {
  return (
    <motion.div style={{ opacity }} className="absolute inset-0">
      <Image
        src={src}
        alt={alt}
        fill
        sizes="(min-width: 1024px) 900px, 100vw"
        {...(priority ? { priority: true } : { loading: "eager" as const })}
        onError={onError}
        className="object-contain object-bottom"
      />
    </motion.div>
  );
}

function Wordmark({ p }: { p: MotionValue<number> }) {
  const y = useTransform(p, [0, 1], ["0%", "-8%"]);
  const scale = useTransform(p, [0, 1], [1, 1.08]);
  const opacity = useTransform(p, [0, 1], [1, 0.6]);

  return (
    <motion.div
      aria-hidden="true"
      style={{ y, scale, opacity }}
      className="pointer-events-none absolute inset-x-0 top-[12%] z-0 flex select-none justify-center md:top-[18%]"
    >
      <svg
        viewBox="0 0 1000 150"
        className="w-full overflow-visible"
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

  const { scrollYProgress } = useScroll({
    target: sectionRef,
    offset: ["start start", "end end"],
  });
  const smooth = useSpring(scrollYProgress, { stiffness: 110, damping: 26, mass: 0.5 });
  const still = useMotionValue(0.5); // reduced motion: hold the three-quarter pose
  const p = reduced ? still : smooth;

  // Pose opacities: short crossfade windows with long holds.
  const sideO = useTransform(p, [0, 0.3, 0.42, 1], [1, 1, 0, 0]);
  const tqO = useTransform(p, [0, 0.3, 0.42, 0.58, 0.7, 1], [0, 0, 1, 1, 0, 0]);
  const frontO = useTransform(p, [0, 0.58, 0.7, 1], [0, 0, 1, 1]);
  const opacities = [sideO, tqO, frontO];

  // "Turning" illusion: yaw + squeeze + blur + dip peak while the pose changes.
  const blur = useTransform(p, T, [0, BLUR_MAX, 0, 0, BLUR_MAX, 0]);
  const dip = useTransform(p, T, [1, DIP_MIN, 1, 1, DIP_MIN, 1]);
  const filter = useMotionTemplate`blur(${blur}px) brightness(${dip})`;
  const yaw = useTransform(p, T, [0, -9, 0, 0, 7, 0]);
  const squeeze = useTransform(p, T, [1, 0.93, 1, 1, 0.94, 1]);
  const scale = useTransform(p, [0, 1], [1, 1.07]);
  const cueOpacity = useTransform(p, [0, 0.08], [1, 0]);

  const handleError = () => {
    if (failed.current) return;
    failed.current = true;
    onAssetError();
  };

  return (
    <section
      ref={sectionRef}
      className={reduced ? "relative" : "relative h-[260vh] max-md:h-[220vh]"}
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
        <Wordmark p={p} />

        {/* Layer 1: robot */}
        <div className="absolute inset-x-0 top-2 z-10 flex h-[62%] justify-center md:bottom-0 md:top-auto md:h-[96%]">
          <motion.div
            style={{
              filter,
              rotateY: yaw,
              scaleX: squeeze,
              scale,
              transformPerspective: 1400,
              transformOrigin: "50% 100%",
            }}
            className="relative aspect-square h-full max-w-full"
          >
            <div
              className="absolute inset-0"
              style={{ WebkitMaskImage: ROBOT_MASK, maskImage: ROBOT_MASK }}
            >
              {POSES.map((pose, i) => (
                <PoseLayer
                  key={pose.src}
                  src={pose.src}
                  alt={pose.alt}
                  opacity={opacities[i]}
                  priority={i === 0}
                  onError={handleError}
                />
              ))}
            </div>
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
            <div className="flex flex-col gap-5 md:col-span-5">
              <span className="eyebrow">MCP security gateway</span>
              <h1 className="font-display text-4xl font-semibold leading-[0.98] tracking-tight text-paper md:text-6xl">
                Let your agent act.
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
                  className="rounded-sm bg-ember px-6 py-3 font-display text-xs font-semibold uppercase tracking-wider text-void shadow-ember-sm transition-all duration-300 hover:-translate-y-0.5 hover:bg-flame hover:shadow-ember"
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

            <div className="hidden md:col-span-3 md:block" />

            <div className="flex flex-col items-start gap-3 md:col-span-4 md:items-end">
              <Link
                href="/boundary"
                className="glass glass-hover group flex items-center gap-3 rounded-sm p-2.5"
              >
                <div className="flex h-11 w-11 items-center justify-center rounded-sm border border-ember/40 bg-void/60 font-mono text-[11px] font-semibold text-ember">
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
                <div className="glass rounded-sm p-4">
                  <div className="text-right font-display text-2xl font-medium text-paper">3</div>
                  <div className="mt-3 font-body text-[11px] leading-snug text-paper/50">
                    Policy outcomes
                    <br />
                    Allow · Ask · Block
                  </div>
                </div>
                <div className="glass rounded-sm p-4">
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