import { Hero } from "@/components/hero";
import { Preloader } from "@/components/preloader";
import { CursorGlow } from "@/components/cursor-glow";
import { CompareSection } from "@/components/compare-section";

export default function Home() {
  return (
    <main className="min-h-screen bg-ink text-paper">
      <Preloader />
      <CursorGlow />
      <Hero />
      <CompareSection />
    </main>
  );
}