"use client";

// Search box: type a municipality, district or governorate name (English or Arabic) and jump there.

import { useState } from "react";
import { AreaIndex, LEVEL_NAME, parentOf, search } from "@/lib/areas";

export default function AreaSearch({ index, onPick }: { index: Map<string, AreaIndex> | null; onPick: (a: AreaIndex) => void }) {
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const hits = index ? search(index, q) : [];

  const pick = (a: AreaIndex) => {
    onPick(a);
    setQ("");
  };

  return (
    <div className="relative w-full">
      <input
        type="search"
        value={q}
        onChange={(e) => (setQ(e.target.value), setActive(0))}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") setActive((i) => Math.min(i + 1, hits.length - 1));
          else if (e.key === "ArrowUp") setActive((i) => Math.max(i - 1, 0));
          else if (e.key === "Enter" && hits[active]) pick(hits[active]);
          else if (e.key === "Escape") setQ("");
        }}
        placeholder="Go to a place…"
        aria-label="Search a municipality or district"
        role="combobox"
        aria-expanded={hits.length > 0}
        aria-controls="area-hits"
        className="h-11 w-full bg-transparent px-3.5 text-sm placeholder:text-muted focus:outline-none"
      />
      {hits.length > 0 && (
        <ul id="area-hits" role="listbox" className="card absolute z-10 mt-1.5 w-full min-w-64 overflow-hidden text-sm">
          {hits.map((a, i) => {
            const parent = index?.get(parentOf(a.pcode));
            return (
              <li key={a.pcode} role="option" aria-selected={i === active}>
                <button
                  onMouseEnter={() => setActive(i)}
                  onClick={() => pick(a)}
                  className={`flex w-full items-baseline justify-between gap-2 px-3 py-2 text-left ${i === active ? "bg-wash" : ""}`}
                >
                  <span>
                    {a.name_en}
                    {a.name_ar && <span className="ml-2 text-muted" lang="ar">{a.name_ar}</span>}
                  </span>
                  <span className="shrink-0 text-xs text-muted">{a.level === 1 ? LEVEL_NAME[1] : parent?.name_en}</span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
