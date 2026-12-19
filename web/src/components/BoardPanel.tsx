"use client";

// Side panel (bottom sheet on phones) for one board: newest wide crop, dates, and the
// history of sightings. Tapping a photo opens the full frames of that pass, with the box drawn.

import { useEffect, useState } from "react";
import { Board, Sighting, photoUrl, supabase } from "@/lib/supabase";

const fmt = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

const STATUS: Record<Board["status"], string> = {
  active: "",
  possibly_removed: "Possibly removed: not seen on the latest drive past it",
  possible_duplicate: "Needs review: may be the same board as a neighbour",
};

export default function BoardPanel({ board, onClose }: { board: Board; onClose: () => void }) {
  const [sightings, setSightings] = useState<Sighting[]>([]);
  const [open, setOpen] = useState<Sighting | null>(null);

  useEffect(() => {
    setOpen(null);
    supabase
      .from("sightings")
      .select("id, seen_at, crop_path, frame_paths")
      .eq("board_id", board.id)
      .order("seen_at", { ascending: false })
      .then(({ data, error }) => (error ? console.error(error) : setSightings(data as Sighting[])));
  }, [board.id]);

  return (
    <aside className="absolute inset-x-0 bottom-0 max-h-[70%] overflow-y-auto rounded-t-xl bg-white p-4 shadow-xl ring-1 ring-black/5 sm:inset-y-3 sm:left-auto sm:right-16 sm:max-h-none sm:w-96 sm:rounded-xl">
      <div className="mb-2 flex items-start justify-between gap-2">
        <div className="text-sm">
          <div>First seen <b>{fmt(board.first_seen)}</b></div>
          <div>Last seen <b>{fmt(board.last_seen)}</b></div>
          <div>{board.sighting_count} sighting{board.sighting_count === 1 ? "" : "s"}</div>
        </div>
        <button onClick={onClose} className="rounded px-2 py-1 text-xl leading-none hover:bg-neutral-100" aria-label="Close">×</button>
      </div>
      {STATUS[board.status] && <p className="mb-2 rounded bg-amber-50 px-2 py-1 text-sm text-amber-800">{STATUS[board.status]}</p>}

      {board.cover_crop_path && (
        <button onClick={() => setOpen(sightings[0] ?? null)} className="block w-full">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={photoUrl(board.cover_crop_path)} alt="Newest photo of the board" className="max-h-72 w-full rounded bg-neutral-100 object-contain" />
        </button>
      )}

      {sightings.length > 1 && (
        <>
          <h3 className="mb-1 mt-3 text-sm font-medium">History</h3>
          <div className="flex gap-2 overflow-x-auto pb-1">
            {sightings.map((s) => (
              <button key={s.id} onClick={() => setOpen(s)} className="shrink-0 text-xs">
                {s.crop_path && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={photoUrl(s.crop_path)} alt="" className="h-20 w-28 rounded bg-neutral-100 object-cover" />
                )}
                {fmt(s.seen_at)}
              </button>
            ))}
          </div>
        </>
      )}

      {open && (
        <div className="fixed inset-0 z-10 overflow-y-auto bg-black/90 p-4" onClick={() => setOpen(null)}>
          <p className="mb-2 text-sm text-white">{fmt(open.seen_at)}: frames from this pass (tap to close)</p>
          <div className="grid gap-2 sm:grid-cols-2">
            {(open.frame_paths ?? []).map((p) => (
              // eslint-disable-next-line @next/next/no-img-element
              <img key={p} src={photoUrl(p)} alt="" className="w-full rounded" />
            ))}
          </div>
        </div>
      )}
    </aside>
  );
}
