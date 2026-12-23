"use client";

// Before/after photo: drag the handle (or use the arrow keys) to wipe between the raw frame and
// the same frame with the detector's boxes. A transparent range input does the dragging, so
// keyboard and screen readers work without extra code.

import Image from "next/image";
import { useState } from "react";

export default function RevealSlider({ raw, boxed, alt, width, height }: { raw: string; boxed: string; alt: string; width: number; height: number }) {
  const [pos, setPos] = useState(58);
  return (
    <div className="relative select-none overflow-hidden rounded-md">
      <Image src={raw} alt={alt} width={width} height={height} priority className="block w-full" />
      <div className="absolute inset-0" style={{ clipPath: `inset(0 0 0 ${pos}%)` }}>
        <Image src={boxed} alt={`${alt}, with the detector's yellow box around each display`} width={width} height={height} priority className="block w-full" />
      </div>

      <span className="pointer-events-none absolute left-3 top-3 rounded-[3px] bg-white/90 px-2 py-1 text-[11px] uppercase tracking-[0.1em] text-ink">Raw frame</span>
      <span className="pointer-events-none absolute right-3 top-3 rounded-[3px] bg-ink/90 px-2 py-1 text-[11px] uppercase tracking-[0.1em] text-white">What the model sees</span>

      <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-signal" style={{ left: `${pos}%` }}>
        <span className="absolute left-1/2 top-1/2 flex h-11 w-11 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full bg-signal text-ink shadow-md">
          <svg viewBox="0 0 20 20" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden><path d="M7 5 2 10l5 5M13 5l5 5-5 5" /></svg>
        </span>
      </div>

      <input
        type="range"
        min={0}
        max={100}
        value={pos}
        onChange={(e) => setPos(Number(e.target.value))}
        aria-label="Wipe between the raw frame and the detector's boxes"
        className="absolute inset-0 h-full w-full cursor-ew-resize opacity-0"
      />
    </div>
  );
}
