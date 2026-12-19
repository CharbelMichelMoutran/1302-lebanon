"use client";

// Permissions without a setup screen: as soon as the recorder opens, the site asks for location,
// then camera, and the phone shows its own "Allow" popups; the user only taps Allow. (Motion is
// asked on the "Start recording" tap instead: iPhone only allows that prompt during a tap.)
//
// The one case a website can't solve: once a phone has blocked the site (or iPhone's
// "Safari Websites" location is set to Never), the browser refuses without showing any popup.
// Only then does this screen show the exact steps to fix it on this phone, plus "try again".

import { useCallback, useEffect, useRef, useState } from "react";

type State = "asking" | "ok" | "blocked" | "off";

const isIOS = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

const FIX: Record<"location" | "location-off" | "camera", { ios: string[]; android: string[] }> = {
  location: {
    ios: [
      "Open the Settings app, then Privacy & Security, then Location Services. Make sure it is On.",
      "In the same list, tap “Safari Websites” and choose “While Using the App”. Turn on “Precise Location”.",
      "Come back here. Tap the “aA” button next to the web address, then Website Settings, then set Location to “Allow”.",
    ],
    android: [
      "Swipe down from the top of the screen and turn on Location.",
      "In Chrome, tap the icon to the left of the web address, then Permissions, and set Location to “Allow”.",
      "If it isn't there: Chrome menu ⋮, Settings, Site settings, Location. Remove this site from “Blocked”.",
    ],
  },
  "location-off": {
    ios: ["Open the Settings app, then Privacy & Security, then Location Services, and turn it On."],
    android: ["Swipe down from the top of the screen and turn on Location (the pin icon)."],
  },
  camera: {
    ios: [
      "Open the Settings app, scroll down to Safari, then Camera, and choose “Allow” or “Ask”.",
      "Come back here. Tap the “aA” button next to the web address, then Website Settings, then set Camera to “Allow”.",
    ],
    android: [
      "In Chrome, tap the icon to the left of the web address, then Permissions, and set Camera to “Allow”.",
      "If it isn't there: Chrome menu ⋮, Settings, Site settings, Camera. Remove this site from “Blocked”.",
    ],
  },
};

function askLocation(): Promise<State> {
  return new Promise((resolve) =>
    navigator.geolocation.getCurrentPosition(
      () => resolve("ok"),
      // timeout = permission granted but no fix yet (indoors): fine, the camera screen waits for GPS
      (e) => resolve(e.code === e.PERMISSION_DENIED ? "blocked" : e.code === e.POSITION_UNAVAILABLE ? "off" : "ok"),
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 },
    ),
  );
}

export default function PermissionSetup({ onReady }: { onReady: (camera: MediaStream) => void }) {
  const [loc, setLoc] = useState<State>("asking");
  const [cam, setCam] = useState<State>("asking");
  const started = useRef(false);

  const run = useCallback(async () => {
    setLoc("asking");
    const l = await askLocation();
    setLoc(l);
    if (l !== "ok") return;
    setCam("asking");
    try {
      const s = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 }, height: { ideal: 1080 }, frameRate: { ideal: 30 } },
      });
      setCam("ok");
      onReady(s);
    } catch (e) {
      setCam((e as Error).name === "NotAllowedError" ? "blocked" : "off");
    }
  }, [onReady]);

  useEffect(() => {
    if (started.current) return; // React dev mode runs effects twice; ask once
    started.current = true;
    run();
  }, [run]);

  // Browsers often keep the old "blocked" answer until the page reloads after a settings change.
  const retry = () => window.location.reload();
  const fix = (key: keyof typeof FIX) => FIX[key][isIOS() ? "ios" : "android"];

  if (loc === "blocked" || loc === "off") {
    return <Fix title={loc === "off" ? "Location is turned off on this phone" : "Location is blocked for this site"} steps={fix(loc === "off" ? "location-off" : "location")} onRetry={retry} />;
  }
  if (cam === "blocked") return <Fix title="Camera is blocked for this site" steps={fix("camera")} onRetry={retry} />;
  if (cam === "off") {
    return (
      <div className="space-y-3 rounded-xl bg-amber-50 p-4 text-amber-900">
        <p>The camera couldn&apos;t start. Close other apps that use the camera, then try again.</p>
        <Big onClick={retry}>Try again</Big>
      </div>
    );
  }
  return (
    <div className="rounded-xl bg-indigo-50 p-4 text-indigo-950">
      <p className="text-lg font-medium">Tap “Allow” on the popups</p>
      <p className="mt-1 text-sm">{loc === "asking" ? "First location, to put boards on the map…" : "Now the camera, to film the road…"}</p>
    </div>
  );
}

function Big({ children, ...p }: React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button {...p} className="w-full rounded-xl bg-indigo-600 py-3.5 text-base font-semibold text-white">{children}</button>;
}

function Fix({ title, steps, onRetry }: { title: string; steps: string[]; onRetry: () => void }) {
  return (
    <div className="space-y-3 rounded-xl bg-amber-50 p-4 text-amber-900">
      <p className="font-medium">{title}. The phone won&apos;t show the popup again until this is fixed:</p>
      <ol className="list-decimal space-y-2 pl-5 text-sm">{steps.map((s) => <li key={s}>{s}</li>)}</ol>
      <Big onClick={onRetry}>I did it, try again</Big>
    </div>
  );
}
