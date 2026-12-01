"use client";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { getHealth } from "@/lib/api-client";

const LINKS: { href: string; label: string }[] = [
  { href: "/proposals", label: "Proposals" },
  { href: "/rails", label: "Rails" },
  { href: "/boundary", label: "Boundary" },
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
  live: { dot: "bg-approve", label: "Backend live" },
  mock: { dot: "bg-amber", label: "Backend live · mock mode" },
  down: { dot: "bg-block", label: "Backend unreachable" },
};

export function Nav() {
  const pathname = usePathname();
  const health = useBackendHealth();

  if (pathname.startsWith("/inject")) return null;

  const ui = HEALTH_UI[health];

  return (
    <header className="sticky top-0 z-40 border-b border-paper/10 bg-[#06070B]/85 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-6">
        <div className="flex items-center gap-8">
          <Link href="/" className="flex items-center gap-2.5">
            <Image src="/images/logo.png" alt="Handrail" width={26} height={26} priority />
            <span className="font-display text-base font-semibold tracking-tight text-paper">
              Handrail
            </span>
          </Link>
          <nav className="flex items-center gap-1">
            {LINKS.map((l) => {
              const active = pathname === l.href || pathname.startsWith(l.href + "/");
              return (
                <Link
                  key={l.href}
                  href={l.href}
                  className={`rounded-sm px-3 py-1.5 font-mono text-xs uppercase tracking-wider transition-colors ${
                    active
                      ? "border border-amber/40 bg-amber/10 text-amber"
                      : "text-paper/60 hover:bg-paper/5 hover:text-paper"
                  }`}
                >
                  {l.label}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex items-center gap-2 rounded-sm border border-paper/10 bg-[#0C0E16] px-2.5 py-1 font-mono text-[11px] text-paper/65">
          <span className={`inline-block h-2 w-2 rounded-full ${ui.dot}`} />
          <span className="hidden sm:inline">{ui.label}</span>
        </div>
      </div>
    </header>
  );
}