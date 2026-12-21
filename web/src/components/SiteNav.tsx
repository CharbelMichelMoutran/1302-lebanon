"use client";

// Top bar: the "1302" wordmark and serif links. The current page is in ink, the others muted;
// "Record a drive" carries the yellow road-sign underline as the main action.

import Link from "next/link";
import { usePathname } from "next/navigation";

export default function SiteNav() {
  const path = usePathname();
  const link = (href: string, label: string, short: string, extra = "") => (
    <Link
      href={href}
      aria-current={path === href ? "page" : undefined}
      className={`whitespace-nowrap py-1 ${path === href ? "text-ink" : "text-muted hover:text-ink"} ${extra}`}
    >
      <span className="hidden sm:inline">{label}</span>
      <span className="sm:hidden">{short}</span>
    </Link>
  );
  return (
    <header className="flex items-center gap-4 border-b border-line bg-paper px-4 py-2.5 sm:px-6">
      <Link href="/" className="flex items-center gap-3" aria-label="1302, home">
        <span className="font-display text-[1.9rem] leading-none tracking-tight">1302</span>
        <span className="hidden text-[10px] uppercase tracking-[0.1em] text-muted md:inline">Lebanon · roadside displays</span>
      </Link>
      <nav className="ml-auto flex items-center gap-4 font-display text-[1.1rem] sm:gap-6 sm:text-[1.2rem]">
        {link("/", "The project", "About", "hidden min-[420px]:inline")}
        {link("/map", "Map", "Map")}
        {link("/guide", "How to film", "Guide")}
        {link("/record", "Record a drive", "Record", "!text-ink border-b-2 border-signal")}
      </nav>
    </header>
  );
}
