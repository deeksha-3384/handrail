import { Preloader } from "@/components/preloader";
import { CursorGlow } from "@/components/cursor-glow";
import { LandingExperience } from "@/components/cinematic/landing-experience";

export default function Home() {
  return (
    <main className="min-h-screen bg-[#06070B] text-paper">
      <Preloader />
      <CursorGlow />
      <LandingExperience />
    </main>
  );
}