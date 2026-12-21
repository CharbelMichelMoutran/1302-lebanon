import Link from "next/link";

// Round "Open the map" badge: a slowly turning ring of text around a navy disc with an arrow.
// The ring stops for people who ask for reduced motion (motion-safe:). className must set a
// position (relative by default, absolute when placed over a photo).

const RING = "OPEN THE MAP · DECREE 1302 · LEBANON · ";

export default function SpinBadge({ className = "relative" }: { className?: string }) {
  return (
    <Link href="/map" aria-label="Open the map" className={`group block h-32 w-32 rounded-full bg-signal text-ink shadow-[0_10px_30px_-12px_rgb(12_26_43/0.5)] sm:h-36 sm:w-36 ${className}`}>
      <svg viewBox="0 0 100 100" className="absolute inset-0 h-full w-full motion-safe:animate-[spin_18s_linear_infinite] motion-safe:group-hover:[animation-duration:6s]" aria-hidden>
        <defs><path id="ring" d="M50 50 m-38 0 a38 38 0 1 1 76 0 a38 38 0 1 1 -76 0" /></defs>
        <text className="fill-current text-[8.6px] font-medium tracking-[0.16em]"><textPath href="#ring">{RING}</textPath></text>
      </svg>
      <span className="absolute inset-[30%] flex items-center justify-center rounded-full bg-ink text-white transition-transform duration-300 group-hover:scale-110">
        <svg viewBox="0 0 20 20" className="h-5 w-5 -rotate-45 transition-transform duration-300 group-hover:rotate-0" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden><path d="M3 10h13M11 5l5 5-5 5" /></svg>
      </span>
    </Link>
  );
}
