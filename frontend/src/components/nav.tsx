"use client";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { getHealth } from "@/lib/api-client";

// Add a link here only when its page exists.
const LINKS: { href: string; label: string }[] = [
  { href: "/proposals", label: "Proposals" },
  { href: "/rails", label: "Rails" },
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
  checking: { dot: "bg-paper/30", label: "Checking…" },
  live: { dot: "bg-approve", label: "Backend live" },
  mock: { dot: "bg-approve", label: "Backend live · mock mode" },
  down: { dot: "bg-block", label: "Backend unreachable" },
};

export function Nav() {
  const pathname = usePathname();
  const health = useBackendHealth();

  if (pathname.startsWith("/inject")) return null;

  const ui = HEALTH_UI[health];

  return (
    <header className="sticky top-0 z-40 border-b border-paper/10 bg-ink/80 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-6">
        <div className="flex items-center gap-8">
          <Link href="/" className="flex items-center gap-2">
            <Image src="/images/logo.png" alt="Handrail" width={28} height={28} priority />
            <span className="font-display text-lg font-semibold text-paper">Handrail</span>
          </Link>
          <nav className="flex items-center gap-1">
            {LINKS.map((l) => {
              const active = pathname === l.href || pathname.startsWith(l.href + "/");
              return (
                <Link
                  key={l.href}
                  href={l.href}
                  className={`font-body text-sm px-3 py-1.5 rounded-md transition-colors ${
                    active
                      ? "bg-paper/10 text-paper"
                      : "text-paper/60 hover:text-paper hover:bg-paper/5"
                  }`}
                >
                  {l.label}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex items-center gap-2 font-mono text-xs text-paper/60">
          <span className={`inline-block h-2 w-2 rounded-full ${ui.dot}`} />
          <span className="hidden sm:inline">{ui.label}</span>
        </div>
      </div>
    </header>
  );
}