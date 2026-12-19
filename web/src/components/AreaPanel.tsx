"use client";

// Panel for one area (governorate, district or municipality / cadastral area): where it sits,
// how many boards it has, and the list of them. Clicking a board opens its own panel.

import { useEffect, useState } from "react";
import { AreaIndex, LEVEL_NAME, lineage } from "@/lib/areas";
import { Board, photoUrl, supabase } from "@/lib/supabase";

const fmt = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

type Props = {
  area: AreaIndex;
  index: Map<string, AreaIndex>;
  onPickArea: (a: AreaIndex | null) => void;
  onPickBoard: (b: Board) => void;
  onClose: () => void;
};

export default function AreaPanel({ area, index, onPickArea, onPickBoard, onClose }: Props) {
  const [boards, setBoards] = useState<Board[] | null>(null);

  useEffect(() => {
    setBoards(null);
    supabase.rpc("boards_in_area", { p: area.pcode }).then(({ data, error }) => (error ? console.error(error) : setBoards(data as Board[])));
  }, [area.pcode]);

  const crumbs = lineage(area.pcode).map((p) => index.get(p)).filter(Boolean) as AreaIndex[];

  return (
    <aside className="absolute inset-x-0 bottom-0 flex max-h-[60%] flex-col rounded-t-xl bg-white shadow-xl ring-1 ring-black/5 sm:inset-y-3 sm:left-3 sm:right-auto sm:max-h-none sm:w-96 sm:rounded-xl">
      <div className="border-b border-neutral-200 p-4">
        <nav className="mb-1 flex flex-wrap items-center gap-1 text-xs text-neutral-500" aria-label="Breadcrumb">
          <button onClick={() => onPickArea(null)} className="hover:underline">Lebanon</button>
          {crumbs.slice(0, -1).map((c) => (
            <span key={c.pcode} className="flex items-center gap-1">
              <span>›</span>
              <button onClick={() => onPickArea(c)} className="hover:underline">{c.name_en}</button>
            </span>
          ))}
        </nav>
        <div className="flex items-start justify-between gap-2">
          <div>
            <h2 className="text-lg font-semibold leading-tight">{area.name_en}</h2>
            {area.name_ar && <p className="text-neutral-600" dir="rtl" lang="ar">{area.name_ar}</p>}
            <p className="text-xs text-neutral-500">{LEVEL_NAME[area.level]}</p>
          </div>
          <button onClick={onClose} className="rounded px-2 py-1 text-xl leading-none hover:bg-neutral-100" aria-label="Close">×</button>
        </div>
        <p className="mt-2 text-sm">
          {boards === null ? "Loading…" : <><b>{boards.length}</b> board{boards.length === 1 ? "" : "s"} recorded</>}
        </p>
      </div>

      <ul className="min-h-0 flex-1 divide-y divide-neutral-100 overflow-y-auto">
        {boards?.map((b) => (
          <li key={b.id}>
            <button onClick={() => onPickBoard(b)} className="flex w-full items-center gap-3 p-2 text-left text-sm hover:bg-neutral-50">
              {b.cover_crop_path ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={photoUrl(b.cover_crop_path)} alt="" className="h-14 w-20 shrink-0 rounded bg-neutral-100 object-cover" loading="lazy" />
              ) : <div className="h-14 w-20 shrink-0 rounded bg-neutral-100" />}
              <div>
                <div>Last seen {fmt(b.last_seen)}</div>
                <div className="text-xs text-neutral-500">
                  {b.sighting_count} sighting{b.sighting_count === 1 ? "" : "s"}
                  {b.status === "possibly_removed" && " · possibly removed"}
                  {b.status === "possible_duplicate" && " · needs review"}
                </div>
              </div>
            </button>
          </li>
        ))}
        {boards?.length === 0 && <li className="p-4 text-sm text-neutral-500">No boards recorded here yet. Record a drive to add some.</li>}
      </ul>
    </aside>
  );
}
