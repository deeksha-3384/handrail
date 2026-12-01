"use client";

import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { Hero } from "@/components/hero";
import { CompareSection } from "@/components/compare-section";
import { ScorecardStrip } from "@/components/scorecard-strip";
import { DiffApprovalDemo } from "@/components/diff-approval-demo";

const CinematicCanvas = dynamic(
  () => import("./cinematic-canvas").then((m) => m.CinematicCanvas),
  { ssr: false }
);

export function LandingExperience() {
  const [enable3D, setEnable3D] = useState(false);

  useEffect(() => {
    const reducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;
    const isDesktop = window.innerWidth >= 768;
    setEnable3D(!reducedMotion && isDesktop);
  }, []);

  return (
    <div id="cinematic-scroll-root" className="relative min-h-screen">
      {enable3D && <CinematicCanvas />}

      <div className="relative z-10">
        <Hero />
        <CompareSection />
        <ScorecardStrip />
        <DiffApprovalDemo />
      </div>
    </div>
  );
}
