"use client";

// "Last seen" filter: one button that opens a short list of ranges (any time, last 30 days...)
// plus a custom from/to. Writes ISO dates ("" = no bound), same as the old two inputs.

import { useEffect, useRef, useState } from "react";

const PRESETS: [string, number | null][] = [["Any time", null], ["Last 30 days", 30], ["Last 6 months", 182], ["Last 12 months", 365]];

const daysAgo = (n: number) => new Date(Date.now() - n * 86_400_000).toISOString().slice(0, 10);

export default function DateFilter({ from, to, onChange }: { from: string; to: string; onChange: (from: string, to: string) => void }) {
  const [open, setOpen] = useState(false);
  const [custom, setCustom] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  // close on outside click or Escape
  useEffect(() => {
    if (!open) return;
    const click = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    const key = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", click);
    document.addEventListener("keydown", key);
    return () => (document.removeEventListener("mousedown", click), document.removeEventListener("keydown", key));
  }, [open]);

  const preset = !to ? PRESETS.find(([, n]) => (n === null ? !from : from === daysAgo(n))) : undefined;
  const label = preset ? preset[0] : `${from || "…"} – ${to || "today"}`;

  return (
    <div ref={box} className="relative">
      <button
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-label={`Last seen: ${label}`}
        className="flex h-11 items-center gap-2 whitespace-nowrap px-3.5 text-sm hover:bg-wash"
      >
        <span className="hidden text-muted sm:inline">Last seen</span>
        <span className="tabular-nums">{label}</span>
        <svg viewBox="0 0 12 12" className="h-3 w-3 text-muted" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden><path d="M3 4.5 6 7.5 9 4.5" /></svg>
      </button>
      {open && (
        <div className="card absolute right-0 z-20 mt-1.5 w-60 py-1 text-sm">
          {PRESETS.map(([name, n]) => (
            <button
              key={name}
              onClick={() => (onChange(n === null ? "" : daysAgo(n), ""), setCustom(false), setOpen(false))}
              className="flex w-full items-center justify-between px-3.5 py-2 text-left hover:bg-wash"
            >
              {name}
              {preset?.[0] === name && <span className="h-1.5 w-1.5 rounded-full bg-ink" aria-label="selected" />}
            </button>
          ))}
          <button onClick={() => setCustom((c) => !c)} className="flex w-full items-center justify-between px-3.5 py-2 text-left hover:bg-wash">
            Custom range
            {!preset && <span className="h-1.5 w-1.5 rounded-full bg-ink" aria-label="selected" />}
          </button>
          {(custom || !preset) && (
            <div className="grid gap-2 border-t border-line px-3.5 pb-2.5 pt-2.5">
              <label className="grid gap-1 text-xs text-muted">
                From
                <input type="date" value={from} onChange={(e) => onChange(e.target.value, to)} className="rounded-[3px] border border-line px-2 py-1.5 text-sm text-ink" />
              </label>
              <label className="grid gap-1 text-xs text-muted">
                To
                <input type="date" value={to} onChange={(e) => onChange(from, e.target.value)} className="rounded-[3px] border border-line px-2 py-1.5 text-sm text-ink" />
              </label>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
