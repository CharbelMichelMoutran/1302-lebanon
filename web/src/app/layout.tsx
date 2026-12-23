import type { Metadata, Viewport } from "next";
import { Geist, Instrument_Serif } from "next/font/google";
import SiteNav from "@/components/SiteNav";
import "./globals.css";
import "maplibre-gl/dist/maplibre-gl.css";

const geist = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const serif = Instrument_Serif({ variable: "--font-instrument-serif", subsets: ["latin"], weight: "400", style: ["normal", "italic"] });

export const metadata: Metadata = {
  metadataBase: new URL("https://lebanon-roadside-displays.vercel.app"),
  title: "1302 · Roadside displays in Lebanon",
  description: "A first-pass audit of roadside displays against Decree 1302, built from drives filmed with a phone.",
  openGraph: {
    type: "website",
    url: "/",
    siteName: "1302",
    title: "1302 · Every board on the road, checked against the law",
    description: "Film a drive with a phone. 1302 finds each roadside display, maps it, and flags the ones that may break Decree 1302, for a person to review.",
    images: [{ url: "/story/hero.jpg", width: 1800, height: 954, alt: "A Lebanese road with the detector's yellow boxes around a poster on a lamppost and boards on a bridge." }],
  },
  twitter: { card: "summary_large_image", images: ["/story/hero.jpg"] },
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className={`${geist.variable} ${serif.variable} antialiased flex h-dvh flex-col`}>
        <SiteNav />
        <main className="relative min-h-0 flex-1">{children}</main>
      </body>
    </html>
  );
}
