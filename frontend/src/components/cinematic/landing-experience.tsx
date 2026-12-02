"use client";

import { useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { CompareSection } from "@/components/compare-section";
import { ScorecardStrip } from "@/components/scorecard-strip";
import { DiffApprovalDemo } from "@/components/diff-approval-demo";
import { PhotoHero } from "./photo-hero";

gsap.registerPlugin(ScrollTrigger);

const CinematicCanvas = dynamic(
  () => import("./cinematic-canvas").then((m) => m.CinematicCanvas),
  { ssr: false }
);

// Set to false to force the original procedural Three.js hero.
const USE_PHOTO_HERO = true;

const SURFACES = [
  "GMAIL API",
  "GOOGLE CALENDAR",
  "MCP GATEWAY",
  "PROVENANCE GRAPH",
  "AUDIT LEDGER",
];

/* Original procedural hero, preserved as the fallback. */
function ProceduralHero() {
  return (
    <section className="relative flex min-h-[94vh] flex-col justify-between overflow-hidden px-6 pb-14 pt-8">
      <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col justify-between">
        <div className="relative mt-2 text-center select-none">
          <h1 className="editorial-in relative z-20 font-display text-5xl font-medium tracking-tight text-paper sm:text-7xl md:text-[5.5rem] lg:text-[6.7rem] lg:leading-[0.94]">
            - let your agent act -
          </h1>
          <div
            aria-hidden="true"
            className="editorial-in relative z-0 -mt-2 font-display text-5xl font-semibold tracking-tight text-paper/10 sm:text-7xl md:-mt-4 md:text-[5.5rem] lg:-mt-6 lg:text-[6.7rem] lg:leading-[0.94]"
          >
            hold the rail
          </div>
          <span className="sr-only">Let your agent act. Hold the rail.</span>
        </div>

        <div className="relative z-20 mt-auto grid grid-cols-1 items-end gap-8 pt-24 md:grid-cols-12">
          <div className="editorial-in flex flex-col gap-5 md:col-span-5">
            <div className="max-w-[220px]">
              <div className="font-mono text-[10px] uppercase tracking-widest text-paper/45">
                Our Role
              </div>
              <p className="mt-1.5 font-body text-xs leading-relaxed text-paper/55">
                An MCP security gateway that intercepts every write and traces
                argument provenance before execution.
              </p>
            </div>
            <div className="flex items-center gap-5 pt-1">
              <Link
                href="/proposals"
                className="relative overflow-hidden border border-paper/15 bg-graphite px-6 py-3 font-display text-xs font-medium tracking-wider text-paper transition-colors hover:border-ember/60 hover:text-ember"
              >
                <span>Open Inbox</span>
                <span className="absolute inset-x-0 bottom-0 h-[2px] bg-gradient-to-r from-block via-ember to-ember" />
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
          <div className="editorial-in flex flex-col items-start gap-3 md:col-span-4 md:items-end">
            <Link
              href="/boundary"
              className="group flex items-center gap-3 border border-paper/12 surface p-2.5 backdrop-blur-xl transition-colors hover:border-ember/50"
            >
              <div className="flex h-11 w-11 items-center justify-center border border-ember/30 bg-graphite font-mono text-[11px] font-semibold text-ember">
                MCP
              </div>
              <div className="pr-2">
                <div className="font-mono text-[9px] uppercase tracking-widest text-paper/40">
                  Trust Boundary
                </div>
                <div className="font-display text-xs font-medium text-paper group-hover:text-ember">
                  Explore Flow →
                </div>
              </div>
            </Link>
          </div>
        </div>
      </div>
    </section>
  );
}

export function LandingExperience() {
  const [enable3D, setEnable3D] = useState(false);
  const [heroMode, setHeroMode] = useState<"photo" | "procedural">(
    USE_PHOTO_HERO ? "photo" : "procedural"
  );
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const reducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;
    const isDesktop = window.innerWidth >= 768;
    setEnable3D(!reducedMotion && isDesktop);
  }, []);

  useEffect(() => {
    let ctx: ReturnType<typeof gsap.context> | undefined;
    let started = false;

    const start = () => {
      if (started) return;
      started = true;
      ctx = gsap.context(() => {
        if (gsap.utils.toArray(".editorial-in").length > 0) {
          gsap.from(".editorial-in", {
            y: 22,
            opacity: 0,
            duration: 0.85,
            stagger: 0.1,
            ease: "power3.out",
          });
        }

        gsap.utils.toArray<HTMLElement>(".editorial-reveal").forEach((el) => {
          gsap.from(el, {
            y: 32,
            opacity: 0,
            duration: 0.75,
            ease: "power2.out",
            scrollTrigger: {
              trigger: el,
              start: "top 84%",
              toggleActions: "play none none reverse",
            },
          });
        });
      }, rootRef);
      ScrollTrigger.refresh();
    };

    // Wait for the preloader (it sets this flag and fires the event).
    if (document.documentElement.dataset.handrailReady === "1") {
      start();
    } else {
      window.addEventListener("handrail:ready", start, { once: true });
    }
    const safety = window.setTimeout(start, 5000);

    return () => {
      window.clearTimeout(safety);
      window.removeEventListener("handrail:ready", start);
      ctx?.revert();
    };
  }, [heroMode]);

  return (
    <div
      id="cinematic-scroll-root"
      ref={rootRef}
      className="relative min-h-screen bg-void text-paper selection:bg-ember/30 selection:text-paper"
    >
      {heroMode === "procedural" && enable3D && <CinematicCanvas />}

      {heroMode === "photo" ? (
        <PhotoHero onAssetError={() => setHeroMode("procedural")} />
      ) : (
        <ProceduralHero />
      )}

      {/* PROTECTED SURFACES STRIP */}
      <section className="relative z-20 border-y border-paper/10 bg-void py-10">
        <div className="mx-auto max-w-5xl px-6 text-center">
          <div className="font-mono text-[10px] uppercase tracking-[0.25em] text-paper/40">
            Protected Execution Surfaces
          </div>
          <div className="mt-5 flex flex-wrap items-center justify-center gap-x-10 gap-y-3">
            {SURFACES.map((surface) => (
              <span
                key={surface}
                className="font-display text-sm font-medium tracking-wider text-paper/55 transition-colors hover:text-ember"
              >
                {surface}
              </span>
            ))}
          </div>
        </div>
      </section>

      {/* EDITORIAL STATEMENT */}
      <section className="editorial-reveal relative z-20 bg-void px-6 py-24">
        <div className="mx-auto max-w-4xl text-center">
          <p className="font-display text-2xl font-medium uppercase leading-snug tracking-tight text-paper sm:text-4xl md:text-[2.6rem] md:leading-[1.18]">
            We make AI agents safer, verifiable, and controllable for{" "}
            <span className="text-paper/25">
              every action — from routine inbox drafts to sensitive external
              writes.
            </span>
          </p>
        </div>
      </section>

      {/* DIFF-APPROVAL CONSOLE SPLIT */}
      <div id="diff-demo" className="editorial-reveal relative z-20 bg-void">
        <DiffApprovalDemo />
      </div>

      {/* WITHOUT HANDRAIL VS WITH HANDRAIL */}
      <div className="editorial-reveal relative z-20 bg-void">
        <CompareSection />
      </div>

      {/* LIVE ARENA SCORECARD */}
      <div className="editorial-reveal relative z-20 bg-void">
        <ScorecardStrip />
      </div>
    </div>
  );
}