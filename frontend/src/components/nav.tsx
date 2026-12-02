"use client";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { getHealth } from "@/lib/api-client";

const INTRO_KEY = "handrail:intro-seen";

const LINKS: { href: string; label: string }[] = [
  { href: "/", label: "Home" },
  { href: "/proposals", label: "Inbox" },
  { href: "/rails", label: "Rails" },
  { href: "/timeline", label: "Timeline" },
  { href: "/arena", label: "Arena" },
  { href: "/boundary", label: "Boundary" },
  { href: "/connect", label: "Connect" },
];

type Health = "checking" | "live" | "mock" | "down";

function useBackendHealth(): Health {
  const [health, setHealth] = useState<Health>("checking");

  useEffect(() => {
    let cancelled = false;
    async function check() {
      try {
        const h = await getHealth();
        if (!cancelled) setHealth(h.mock_mode ? "mock" : "live");
      } catch {
        if (!cancelled) setHealth("down");
      }
    }
    check();
    const timer = setInterval(check, 15000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  return health;
}

const HEALTH_UI: Record<Health, { dot: string; label: string }> = {
  checking: { dot: "bg-paper/30", label: "Checking..." },
  live: { dot: "bg-approve shadow-[0_0_8px_#2BB673]", label: "Gateway Live" },
  mock: { dot: "bg-caution shadow-[0_0_8px_#F5A524]", label: "Gateway Live · Mock" },
  down: { dot: "bg-block shadow-[0_0_8px_#E5484D]", label: "Gateway Offline" },
};

/** Going Home replays the intro. */
function replayIntro() {
  try {
    window.sessionStorage.removeItem(INTRO_KEY);
  } catch {
    /* storage unavailable */
  }
}

export function Nav() {
  const pathname = usePathname();
  const health = useBackendHealth();

  if (pathname.startsWith("/inject")) return null;

  const ui = HEALTH_UI[health];

  return (
    <header className="sticky top-0 z-40 border-b border-paper/10 bg-void/70 backdrop-blur-xl">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-6">
        <div className="flex min-w-0 items-center gap-8">
          <Link
            href="/"
            onClick={replayIntro}
            className="group flex shrink-0 items-center gap-2.5"
          >
            <Image src="/images/logo.png" alt="Handrail" width={26} height={26} priority />
            <span className="font-display text-base font-bold tracking-[0.12em] text-paper transition-colors group-hover:text-ember">
              HANDRAIL
            </span>
          </Link>
          <nav className="flex items-center gap-1 overflow-x-auto">
            {LINKS.map((l) => {
              const active =
                l.href === "/"
                  ? pathname === "/"
                  : pathname === l.href || pathname.startsWith(l.href + "/");
              return (
                <Link
                  key={l.href}
                  href={l.href}
                  onClick={l.href === "/" ? replayIntro : undefined}
                  className={`relative rounded-lg px-3 py-1.5 font-mono text-xs uppercase tracking-wider transition-all duration-300 ${
                    active
                      ? "bg-paper/[0.06] text-paper"
                      : "text-paper/55 hover:-translate-y-px hover:bg-paper/5 hover:text-paper"
                  }`}
                >
                  {l.label}
                  {active && (
                    <span className="absolute inset-x-2 bottom-0 h-[2px] rounded-full bg-gradient-to-r from-rust via-ember to-glow shadow-ember-sm" />
                  )}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="glass flex shrink-0 items-center gap-2 rounded-full px-3 py-1 font-mono text-[11px] text-paper/70">
          <span className={`inline-block h-2 w-2 rounded-full ${ui.dot}`} />
          <span className="hidden sm:inline">{ui.label}</span>
        </div>
      </div>
    </header>
  );
}