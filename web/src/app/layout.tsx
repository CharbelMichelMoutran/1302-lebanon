import type { Metadata, Viewport } from "next";
import { Geist } from "next/font/google";
import Link from "next/link";
import "./globals.css";
import "maplibre-gl/dist/maplibre-gl.css";

const geist = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Roadside Displays Lebanon",
  description: "A map of roadside displays, built from drives filmed with a phone.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className={`${geist.variable} antialiased flex h-dvh flex-col`}>
        <header className="flex items-center gap-4 border-b border-neutral-200 bg-white px-4 py-2 text-sm">
          <Link href="/" className="font-semibold">Roadside Displays</Link>
          <nav className="ml-auto flex gap-4">
            <Link href="/">Map</Link>
            <Link href="/record">Record</Link>
            <Link href="/guide">How to film</Link>
          </nav>
        </header>
        <main className="relative min-h-0 flex-1">{children}</main>
      </body>
    </html>
  );
}
