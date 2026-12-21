"use client";

// "Ask the map": type what you want in plain words ("posters on electricity poles in Jounieh",
// "possible violations seen this month"). The server turns it into a Filter. The bar only shows
// after the "Search the map" button is clicked; Escape or × folds it back.

import { useState } from "react";
import type { Filter } from "@/lib/search";

export function SearchIcon({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg viewBox="0 0 16 16" className={className} fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden>
      <circle cx="7" cy="7" r="5" /><path d="M11 11l3.5 3.5" />
    </svg>
  );
}

export default function AskBar({ onFilter, onClose }: { onFilter: (f: Filter | null) => void; onClose: () => void }) {
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const ask = async () => {
    if (!q.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const r = await fetch("/api/search", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ q }) });
      if (!r.ok) throw new Error();
      onFilter((await r.json()) as Filter);
      onClose();
    } catch {
      setError("Search didn't work. Try again, or use simpler words.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <form onSubmit={(e) => (e.preventDefault(), ask())} className="flex h-11 items-center gap-2 pl-3.5 pr-1">
        <SearchIcon className="h-4 w-4 shrink-0 text-muted" />
        <label htmlFor="ask" className="sr-only">Search the map</label>
        <input
          id="ask"
          autoFocus
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => e.key === "Escape" && onClose()}
          placeholder="Posters on poles in Zahle…"
          className="min-w-0 flex-1 bg-transparent text-[15px] placeholder:text-muted focus:outline-none"
        />
        <button type="submit" disabled={busy || !q.trim()} className="btn px-3.5 py-2 text-base">
          {busy ? "Searching…" : "Search"}
        </button>
        <button type="button" onClick={onClose} className="flex h-9 w-9 items-center justify-center text-xl leading-none text-muted hover:text-ink" aria-label="Close search">×</button>
      </form>
      {error && <p className="px-3.5 pb-2 text-xs text-red-700" role="alert">{error}</p>}
    </div>
  );
}
