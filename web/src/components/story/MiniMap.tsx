"use client";

// A drawn mini map for the "Using the map" section: tap a dot to see what the real map shows for
// that board (photo, verdict, article). Dots use the same verdict colours as the real map.

import Image from "next/image";
import { useState } from "react";
import { VERDICT_COLOR } from "@/lib/supabase";

type Dot = { x: number; y: number; verdict: "violation" | "clear" | "pending"; title: string; note: string; photo?: string };

const DOTS: Dot[] = [
  { x: 96, y: 46, verdict: "violation", title: "Poster on a lamppost", note: "Possible violation of Art. 4-4. Needs review.", photo: "/story/lamppost-close.jpg" },
  { x: 160, y: 104, verdict: "violation", title: "Boards on a pedestrian bridge", note: "Possible violation of Art. 4-5. Needs review.", photo: "/story/bridge.jpg" },
  { x: 226, y: 150, verdict: "violation", title: "Poster on a pole in the median", note: "Possible violation of Art. 4-4. Needs review.", photo: "/story/pole-median.jpg" },
  { x: 350, y: 194, verdict: "clear", title: "Billboard on its own pole", note: "Nothing found in the articles we can check.", photo: "/story/billboard.jpg" },
  { x: 300, y: 118, verdict: "pending", title: "Just found", note: "Not described yet. It turns red or blue in a few seconds." },
];

export default function MiniMap() {
  const [sel, setSel] = useState(0);
  const d = DOTS[sel];
  return (
    <div className="grid overflow-hidden rounded-md bg-white shadow-[0_0_0_1px_var(--color-line)] md:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
      <div className="relative min-h-64 bg-[#edf1f5]">
        <svg viewBox="0 0 420 260" preserveAspectRatio="xMidYMid slice" className="absolute inset-0 h-full w-full">
          <path fill="#d6e1ec" d="M0 0 H70 C60 60 90 120 64 180 C50 215 58 240 52 260 H0 Z" />
          <g fill="none" stroke="#fff" strokeLinecap="round">
            <path strokeWidth="9" d="M88 0 C80 70 102 130 82 260" />
            <path strokeWidth="5" d="M86 110 C170 100 260 130 420 96" />
            <path strokeWidth="4" d="M210 0 C220 80 200 160 236 260" />
            <path strokeWidth="3" d="M236 180 C300 170 360 200 420 190" />
            <path strokeWidth="3" d="M90 200 C140 196 180 210 230 204" />
          </g>
          <g aria-hidden="true">
            <circle cx="150" cy="201" r="13" fill="#0c1a2b" />
            <text x="150" y="205" textAnchor="middle" fontSize="11" fontWeight="600" fill="#fff">12</text>
          </g>
          {DOTS.map((dot, i) => (
            <g
              key={i}
              role="button"
              tabIndex={0}
              aria-label={dot.title}
              aria-pressed={i === sel}
              onClick={() => setSel(i)}
              onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), setSel(i))}
              className="cursor-pointer outline-none [&:focus-visible>circle:last-child]:stroke-ink"
            >
              {i === sel && <circle cx={dot.x} cy={dot.y} r="13" fill={VERDICT_COLOR[dot.verdict]} opacity="0.2" className="motion-safe:animate-pulse" />}
              <circle cx={dot.x} cy={dot.y} r="14" fill="transparent" />
              <circle cx={dot.x} cy={dot.y} r={i === sel ? 8 : 6} fill={VERDICT_COLOR[dot.verdict]} stroke="#fff" strokeWidth="2" />
            </g>
          ))}
        </svg>
        <span className="pointer-events-none absolute bottom-3 left-3 rounded-[3px] bg-white/90 px-2 py-1 text-xs text-muted">Tap a dot</span>
      </div>
      <div className="grid content-start gap-3 p-5" aria-live="polite">
        {d.photo ? (
          <Image key={d.photo} src={d.photo} alt={d.title} width={1800} height={1000} className="aspect-[16/10] w-full rounded-[3px] object-cover" />
        ) : (
          <div className="flex aspect-[16/10] w-full items-center justify-center rounded-[3px] bg-wash text-sm text-muted">Photo arrives with the description</div>
        )}
        <div className="flex items-center gap-2">
          <span className="h-2.5 w-2.5 rounded-full" style={{ background: VERDICT_COLOR[d.verdict] }} aria-hidden />
          <span className="font-display text-2xl leading-none">{d.title}</span>
        </div>
        <p className="text-sm text-muted">{d.note}</p>
      </div>
    </div>
  );
}
