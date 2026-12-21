"use client";

// Side panel (bottom sheet on phones) for one board: newest wide crop with the detection box,
// the Decree 1302 verdict and flags, Astra's description, what could NOT be checked, and the
// history of sightings. Tapping a photo opens the full frames of that pass.

import { useEffect, useState } from "react";
import labels from "@/lib/attributes.json";
import { Attributes, Board, Flag, Sighting, VERDICT_COLOR, photoUrl, supabase } from "@/lib/supabase";

const fmt = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

const STATUS: Record<Board["status"], string> = {
  active: "",
  possible_duplicate: "Needs review: may be the same board as a neighbour",
};

const VERDICT: Record<Board["verdict"], string> = {
  violation: "Possible violation, needs review",
  clear: "No violation found in the articles we can check",
  pending: "Not classified yet",
};

const ATTRS = labels.attributes as Record<string, { question: string; choices: Record<string, string> }>;
const SHOWN = ["structure", "mounted_on", "content", "condition", "location"];
const label = (k: string, v?: string) => (v ? ATTRS[k]?.choices[v] ?? v : "—");

// Content readable enough to say "the ad changed" between two passes.
const READABLE = (c?: string) => !!c && c !== "unreadable";

export default function BoardPanel({ board, onClose }: { board: Board; onClose: () => void }) {
  const [sightings, setSightings] = useState<Sighting[]>([]);
  const [flags, setFlags] = useState<Flag[]>([]);
  const [open, setOpen] = useState<Sighting | null>(null);
  const [showBox, setShowBox] = useState(true);

  useEffect(() => {
    setOpen(null);
    supabase
      .from("sightings")
      .select("id, seen_at, crop_path, frame_paths, crop_box, attributes")
      .eq("board_id", board.id)
      .order("seen_at", { ascending: false })
      .then(({ data, error }) => (error ? console.error(error) : setSightings(data as Sighting[])));
    supabase
      .from("flags")
      .select("article, status, details")
      .eq("board_id", board.id)
      .neq("status", "dismissed")
      .order("article")
      .then(({ data, error }) => (error ? console.error(error) : setFlags(data as Flag[])));
  }, [board.id, board.verdict]);

  const newest = sightings[0];
  const a: Attributes | null = board.attributes;

  return (
    <aside className="absolute inset-x-0 bottom-0 max-h-[70%] overflow-y-auto rounded-t-lg bg-white shadow-[0_0_0_1px_var(--color-line),0_10px_30px_-14px_rgb(12_26_43/0.25)] p-5 sm:inset-y-3 sm:left-auto sm:right-16 sm:max-h-none sm:w-96 sm:rounded-lg">
      <div className="mb-2 flex items-start justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-medium" style={{ color: VERDICT_COLOR[board.verdict] }}>
          <span className="inline-block h-3 w-3 rounded-full" style={{ background: VERDICT_COLOR[board.verdict] }} />
          {VERDICT[board.verdict]}
        </div>
        <button onClick={onClose} className="-mr-1 -mt-1 flex h-9 w-9 items-center justify-center rounded-[3px] text-xl leading-none hover:bg-wash" aria-label="Close">×</button>
      </div>
      {(a?.content === "political" || a?.content === "religious") && (
        <p className="mb-2 text-xs text-muted">Content: <Tag kind={a.content} /> (treated as an advertisement: Decree 1302 has no exemption)</p>
      )}
      {STATUS[board.status] && <p className="mb-2 rounded bg-amber-50 px-2 py-1 text-sm text-amber-800">{STATUS[board.status]}</p>}

      {board.cover_crop_path && (
        <div className="relative">
          <button onClick={() => setOpen(newest ?? null)} className="block w-full">
            <CropWithBox path={board.cover_crop_path} box={showBox ? newest?.crop_box ?? null : null} className="max-h-72" />
          </button>
          {newest?.crop_box && (
            <button onClick={() => setShowBox((x) => !x)} className="absolute right-2 top-2 rounded-[3px] bg-white/90 px-2.5 py-1 text-xs shadow-sm ring-1 ring-line">
              {showBox ? "Hide box" : "Show box"}
            </button>
          )}
        </div>
      )}

      {flags.length > 0 && (
        <ul className="mt-3 space-y-1.5">
          {flags.map((f) => (
            <li key={f.article} className="rounded-xl bg-red-50 px-3 py-2 text-sm text-red-900 ring-1 ring-red-100">
              <b>{f.article}</b>
              {f.details?.tag && <Tag kind={f.details.tag} />}: {f.details?.reason}
            </li>
          ))}
        </ul>
      )}

      {a && (
        <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
          {SHOWN.map((k) => (
            <div key={k} className="contents">
              <dt className="text-muted capitalize">{k.replace("_", " ")}</dt>
              <dd>{label(k, a[k])}</dd>
            </div>
          ))}
          {a.reason && <dd className="col-span-2 mt-2 border-l-2 border-line pl-3 font-display text-base italic leading-snug text-ink">“{a.reason}”<span className="ml-1.5 font-sans text-xs not-italic text-muted">AI description</span></dd>}
        </dl>
      )}

      <div className="mt-4 text-xs text-muted">
        First seen {fmt(board.first_seen)} · last seen {fmt(board.last_seen)} · {board.sighting_count} sighting{board.sighting_count === 1 ? "" : "s"}
      </div>

      {board.verdict !== "pending" && (
        <details className="mt-2 text-xs text-muted">
          <summary className="cursor-pointer hover:text-ink">Not checked automatically</summary>
          <ul className="mt-1 list-disc space-y-0.5 pl-4">
            {Object.entries(labels.not_checkable).map(([art, why]) => <li key={art}><b>{art}</b>: {why}</li>)}
          </ul>
        </details>
      )}

      {sightings.length > 1 && (
        <>
          <h3 className="mb-2 mt-5 font-display text-xl">History</h3>
          <div className="flex gap-2 overflow-x-auto pb-1">
            {sightings.map((s, i) => {
              const prev = sightings[i + 1]?.attributes?.content;
              const cur = s.attributes?.content;
              const changed = READABLE(cur) && READABLE(prev) && cur !== prev;
              return (
                <button key={s.id} onClick={() => setOpen(s)} className="w-28 shrink-0 text-left text-xs">
                  {s.crop_path && <CropWithBox path={s.crop_path} box={s.crop_box} className="h-20" cover />}
                  {fmt(s.seen_at)}
                  {changed && <div className="font-medium text-ink">Ad changed</div>}
                </button>
              );
            })}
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

function Tag({ kind }: { kind: "political" | "religious" }) {
  return <span className="ml-1.5 rounded-full bg-violet-100 px-2 py-0.5 text-xs font-medium capitalize text-violet-800">{kind}</span>;
}

// The crop with the detection box drawn as an overlay (box = fractions of the crop), so users
// can tell exactly which object was detected and spot flukes. `cover` fills a fixed thumbnail.
function CropWithBox({ path, box, className = "", cover = false }: {
  path: string; box: [number, number, number, number] | null; className?: string; cover?: boolean;
}) {
  if (cover) {
    return (
      <div className={`w-full overflow-hidden rounded-lg bg-wash ${className}`}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={photoUrl(path)} alt="" className="h-full w-full object-cover" />
      </div>
    );
  }
  // The inner wrapper shrinks to the image's own size, so box percentages line up with the photo.
  return (
    <div className={`flex w-full justify-center rounded-lg bg-wash ${className}`}>
      <span className="relative inline-block">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={photoUrl(path)} alt="Board photo" className="block max-h-72 max-w-full" />
        {box && (
          <span
            className="pointer-events-none absolute border-2 border-red-600"
            style={{ left: `${box[0] * 100}%`, top: `${box[1] * 100}%`, width: `${(box[2] - box[0]) * 100}%`, height: `${(box[3] - box[1]) * 100}%` }}
          />
        )}
      </span>
    </div>
  );
}
