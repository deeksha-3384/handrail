"use client";
import { useRef } from "react";
import Image from "next/image";
import Link from "next/link";
import {
  motion,
  useMotionValue,
  useScroll,
  useSpring,
  useTransform,
} from "framer-motion";

const FADE_MASK =
  "radial-gradient(ellipse 62% 62% at 50% 50%, #000 45%, transparent 78%)";

export function Hero() {
  const sectionRef = useRef<HTMLElement>(null);
  const robotRef = useRef<HTMLDivElement>(null);

  // Cursor tilt
  const mouseX = useMotionValue(0);
  const mouseY = useMotionValue(0);
  const spring = { damping: 20, stiffness: 150 };
  const tiltX = useSpring(useTransform(mouseY, [-0.5, 0.5], [10, -10]), spring);
  const tiltY = useSpring(useTransform(mouseX, [-0.5, 0.5], [-12, 12]), spring);

  // Scroll depth
  const { scrollYProgress } = useScroll({
    target: sectionRef,
    offset: ["start start", "end start"],
  });
  const scrollRotY = useTransform(scrollYProgress, [0, 1], [0, 35]);
  const scrollRotX = useTransform(scrollYProgress, [0, 1], [0, -10]);
  const robotY = useTransform(scrollYProgress, [0, 1], [0, 160]);
  const robotScale = useTransform(scrollYProgress, [0, 1], [1, 1.25]);
  const glowOpacity = useTransform(scrollYProgress, [0, 0.8], [1, 0.2]);
  const textY = useTransform(scrollYProgress, [0, 1], [0, -90]);
  const textOpacity = useTransform(scrollYProgress, [0, 0.7], [1, 0]);

  // Cursor tilt + scroll rotation combined
  const rotateX = useTransform([tiltX, scrollRotX], ([a, b]: number[]) => a + b);
  const rotateY = useTransform([tiltY, scrollRotY], ([a, b]: number[]) => a + b);

  function handleMouseMove(e: React.MouseEvent<HTMLDivElement>) {
    const rect = robotRef.current?.getBoundingClientRect();
    if (!rect) return;
    mouseX.set((e.clientX - rect.left) / rect.width - 0.5);
    mouseY.set((e.clientY - rect.top) / rect.height - 0.5);
  }

  function handleMouseLeave() {
    mouseX.set(0);
    mouseY.set(0);
  }

  return (
    <section
      ref={sectionRef}
      className="relative min-h-screen overflow-hidden border-b border-paper/10"
    >
      {/* Background layers */}
      <div className="absolute inset-0 -z-10">
        <Image
          src="/images/textures/circuit-haze.png"
          alt=""
          fill
          priority
          className="object-cover opacity-30"
        />
        <div className="absolute inset-0 bg-gradient-to-b from-ink/30 via-ink/70 to-ink" />
        <div
          className="absolute inset-0"
          style={{
            background:
              "radial-gradient(60% 50% at 75% 50%, rgba(229,72,77,0.18), rgba(245,165,36,0.08) 45%, transparent 75%)",
          }}
        />
      </div>

      <div className="mx-auto grid min-h-screen max-w-6xl grid-cols-1 items-center gap-10 px-6 py-20 md:grid-cols-2">
        {/* Text */}
        <motion.div
          style={{ y: textY, opacity: textOpacity }}
          className="flex flex-col gap-6"
        >
          <span className="font-mono text-xs uppercase tracking-widest text-amber">
            MCP security gateway
          </span>
          <h1 className="font-display text-4xl leading-tight text-paper md:text-6xl">
            Let your agent act.
            <br />
            <span className="bg-gradient-to-r from-block to-amber bg-clip-text text-transparent">
              Hold the rail.
            </span>
          </h1>
          <p className="max-w-md font-body text-base text-paper/70 md:text-lg">
            Handrail sits between any AI agent and your apps. Every write becomes a
            reviewable proposal, every argument carries its origin, and nothing
            untrusted reaches a sensitive action without your say.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              href="/proposals"
              className="rounded-lg bg-approve px-6 py-3 font-display text-sm font-semibold text-ink transition-all duration-300 hover:-translate-y-0.5 hover:shadow-[0_8px_30px_rgba(43,182,115,0.35)]"
            >
              Open the Proposal Inbox
            </Link>
            <Link
              href="/rails"
              className="rounded-lg border border-paper/20 px-6 py-3 font-display text-sm font-semibold text-paper transition-all duration-300 hover:-translate-y-0.5 hover:border-amber/60 hover:bg-paper/5"
            >
              Configure Rails
            </Link>
          </div>
        </motion.div>

        {/* Robot */}
        <div
          ref={robotRef}
          onMouseMove={handleMouseMove}
          onMouseLeave={handleMouseLeave}
          style={{ perspective: 1000 }}
          className="relative mx-auto aspect-[16/11] w-full max-w-xl"
        >
          <motion.div
            aria-hidden
            style={{ opacity: glowOpacity }}
            className="absolute inset-[10%] rounded-full bg-gradient-to-br from-block/30 to-amber/25 blur-3xl"
          />
          <motion.div
            style={{
              rotateX,
              rotateY,
              y: robotY,
              scale: robotScale,
              transformStyle: "preserve-3d",
            }}
            className="relative h-full w-full"
          >
            <div
              className="relative h-full w-full"
              style={{ WebkitMaskImage: FADE_MASK, maskImage: FADE_MASK }}
            >
              <Image
                src="/images/hero/guardian-robot.png"
                alt="Handrail guardian"
                fill
                priority
                className="object-cover"
              />
            </div>
          </motion.div>
        </div>
      </div>
    </section>
  );
}