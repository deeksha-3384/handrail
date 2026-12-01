"use client";
import { useState } from "react";
import type { Argument, Trust } from "@/lib/types";

const TRUST_STYLE: Record<Trust, string> = {
  trusted: "border-rail/60 text-rail bg-rail/10",
  derived: "border-paper/30 text-paper/70 bg-paper/5",
  untrusted: "border-block/60 text-block bg-block/10",
  unknown: "border-block/60 text-block",
};

const TRUST_TEXT: Record<Trust, string> = {
  trusted: "text-rail",
  derived: "text-paper/70",
  untrusted: "text-block",
  unknown: "text-block",
};

const TRUST_LABEL: Record<Trust, string> = {
  trusted: "Trusted",
  derived: "Derived",
  untrusted: "Untrusted",
  unknown: "Unknown",
};

function formatValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "string") return value.length > 40 ? value.slice(0, 40) + "…" : value;
  return JSON.stringify(value);
}

export function TaintChip({ argument }: { argument: Argument }) {
  const [open, setOpen] = useState(false);
  const hatched = argument.trust === "unknown";

  return (
    <div className="relative inline-block">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => setOpen(false)}
        className={`font-mono text-xs px-2 py-1 rounded border cursor-help ${TRUST_STYLE[argument.trust]}`}
        style={
          hatched
            ? {
                backgroundImage:
                  "repeating-linear-gradient(45deg, rgb(var(--color-block-red) / 0.15) 0 4px, transparent 4px 8px)",
              }
            : undefined
        }
      >
        {argument.is_sink && <span className="mr-1">▶</span>}
        {argument.name}: {formatValue(argument.value)}
      </button>

      {open && (
        <div className="absolute z-20 top-full left-0 mt-1 w-64 rounded-lg border border-paper/20 bg-ink p-3 text-xs font-body shadow-xl">
          <div className="flex items-center justify-between mb-1">
            <span className={`font-semibold ${TRUST_TEXT[argument.trust]}`}>
              {TRUST_LABEL[argument.trust]}
            </span>
            {argument.is_sink && <span className="text-paper/50 font-mono">sink argument</span>}
          </div>
          {argument.origin ? (
            <div className="text-paper/60 mb-1">
              Origin: <span className="text-paper">{argument.origin.type}</span>
              {argument.origin.source_id && (
                <span className="text-paper/40"> ({argument.origin.source_id})</span>
              )}
            </div>
          ) : (
            <div className="text-paper/60 mb-1">No origin provided</div>
          )}
          {argument.snippet && (
            <div className="text-paper/80 border-t border-paper/10 pt-1 mt-1 italic">
              “{argument.snippet}”
            </div>
          )}
        </div>
      )}
    </div>
  );
}