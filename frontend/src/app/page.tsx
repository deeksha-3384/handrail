import { Preloader } from "@/components/preloader";
import { LandingExperience } from "@/components/cinematic/landing-experience";

export default function Home() {
  return (
    <main className="min-h-screen bg-void text-paper">
      <Preloader />
      <LandingExperience />
    </main>
  );
}