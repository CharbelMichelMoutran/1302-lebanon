"use client";

// The only way to film: video + GPS recorded together in the browser, cut into 2-minute
// segments that are saved on the phone and uploaded in the background.
//
//   check browser -> permissions (camera, GPS, motion) -> align (GPS lock + phone angle)
//   -> recording -> stopped (uploads finish, processing status)

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { supabase } from "@/lib/supabase";
import { GpsPoint, putSegment } from "@/lib/recorder/store";
import { UploadState, drain } from "@/lib/recorder/uploader";
import PermissionSetup from "./PermissionSetup";

const SEGMENT_MS = 2 * 60 * 1000;   // free Supabase plan: 50 MB per file
const BITRATE = 3_000_000;           // ~45 MB per 2-minute segment at 1080p
const GPS_OK_M = 50;                 // need a fix at least this accurate to start (the only hard requirement)
const PRE_ROLL_MS = 3000;            // GPS fixes from just before a segment, for interpolation

type Phase = "checking" | "unsupported" | "intro" | "align" | "recording" | "stopped";
// ok/msg = advisory angle hint (never blocks recording); uiRot = degrees to turn the overlay;
// up = phone edge pointing up, saved with each segment so the worker knows whether to turn the video
type PhoneUp = "top" | "bottom" | "left" | "right";
type Tilt = { ok: boolean; msg: string; uiRot: number; up: PhoneUp } | null;

function needsMotionPermission(): boolean {
  return typeof DeviceMotionEvent !== "undefined" &&
    typeof (DeviceMotionEvent as unknown as { requestPermission?: unknown }).requestPermission === "function";
}

function inAppBrowser(): boolean {
  return /FBAN|FBAV|Instagram|WhatsApp|Line\/|Snapchat|; wv\)/i.test(navigator.userAgent);
}

function pickMime(): { mime: string; ext: "mp4" | "webm" } | null {
  for (const [mime, ext] of [
    ["video/mp4;codecs=avc1", "mp4"],
    ["video/mp4", "mp4"],
    ["video/webm;codecs=vp9", "webm"],
    ["video/webm", "webm"],
  ] as const) {
    if (typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(mime)) return { mime, ext };
  }
  return null;
}

const isIOS = () => /iPhone|iPad|iPod/.test(navigator.userAgent);

/** Angle hint from the gravity sensor, never from the screen shape: with rotation lock on (very
 *  common) the page stays portrait even when the phone is held sideways. Very lenient, advisory
 *  only: it flags clearly wrong angles and never blocks recording.
 *  Also returns how far to turn the on-screen overlay so its text reads upright however the
 *  phone is held (the camera preview itself already looks right to the user). */
function checkTilt(raw: { x: number; y: number; z: number }): Tilt {
  // "up" in phone coordinates (x = right edge, y = top edge, z = out of the screen).
  // iPhone Safari reports these with the opposite sign to Android.
  const s = isIOS() ? -1 : 1;
  const u = { x: s * raw.x, y: s * raw.y, z: s * raw.z };
  const n = Math.hypot(u.x, u.y, u.z) || 9.81;
  const sideways = Math.abs(u.x) > Math.abs(u.y);
  const screenPortrait = window.innerHeight > window.innerWidth;
  const uiRot = sideways && screenPortrait ? (u.x > 0 ? 90 : -90) : 0;
  const up: PhoneUp = sideways ? (u.x > 0 ? "right" : "left") : u.y > 0 ? "top" : "bottom";
  if (!sideways) return { ok: false, msg: "Tip: hold the phone sideways", uiRot, up };
  if (Math.abs(u.z) / n > 0.8) return { ok: false, msg: "Tip: point the camera at the road ahead", uiRot, up };
  return { ok: true, msg: "", uiRot, up };
}

export default function Recorder() {
  const [phase, setPhase] = useState<Phase>("checking"); // check the browser before any permission popup
  const [problem, setProblem] = useState<string | null>(null);
  const [fix, setFix] = useState<GeolocationPosition | null>(null);
  const [tilt, setTilt] = useState<Tilt>(null);
  const [elapsed, setElapsed] = useState(0);
  const [upload, setUpload] = useState<UploadState>({ pending: 0 });
  const [drive, setDrive] = useState<{ id: string; status: string; boards_found: number } | null>(null);

  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const watchId = useRef<number | null>(null);
  const wakeLock = useRef<WakeLockSentinel | null>(null);
  const gpsLog = useRef<GpsPoint[]>([]);       // all fixes of the drive, absolute ms timestamps in t
  const rec = useRef<MediaRecorder | null>(null);
  const seg = useRef({ idx: 0, start: 0 });
  const driveId = useRef<string | null>(null);
  const recording = useRef(false);
  const format = useRef<{ mime: string; ext: "mp4" | "webm" } | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const kick = useCallback(() => void drain(setUpload), []);

  // On load: refuse unusable browsers, and resume uploads left over from an earlier session.
  useEffect(() => {
    format.current = pickMime();
    if (inAppBrowser()) {
      setPhase("unsupported");
      setProblem("This app's built-in browser can't record. Tap ⋯ and choose “Open in Safari” or “Open in Chrome”.");
    } else if (!format.current || !navigator.mediaDevices?.getUserMedia || !navigator.geolocation) {
      setPhase("unsupported");
      setProblem("This browser can't record video with GPS. Please open this page in Safari (iPhone) or Chrome (Android).");
    } else {
      setPhase("intro");
    }
    kick();
    window.addEventListener("online", kick);
    return () => window.removeEventListener("online", kick);
  }, [kick]);

  // Live processing status of the drive (Supabase Realtime on the drives table).
  useEffect(() => {
    if (!drive?.id) return;
    const ch = supabase
      .channel(`drive-${drive.id}`)
      .on("postgres_changes", { event: "UPDATE", schema: "public", table: "drives", filter: `id=eq.${drive.id}` },
        (p) => setDrive(p.new as typeof drive))
      .subscribe();
    return () => void supabase.removeChannel(ch);
  }, [drive?.id]);

  const keepAwake = useCallback(async () => {
    try {
      wakeLock.current = await navigator.wakeLock?.request("screen");
    } catch {
      /* not supported or denied: the guide tells users to turn off auto-lock */
    }
  }, []);

  useEffect(() => {
    const onVis = () => document.visibilityState === "visible" && recording.current && keepAwake();
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, [keepAwake]);

  // Called by PermissionSetup once location and camera are allowed (asked automatically on open).
  const onPermissions = useCallback((camera: MediaStream) => {
    stream.current = camera;
    watchId.current = navigator.geolocation.watchPosition(
      (p) => {
        setFix(p);
        setProblem(null);
        gpsLog.current.push({
          t: p.timestamp, lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy,
          heading: p.coords.heading ?? null, speed: p.coords.speed ?? null,
        });
      },
      (e) => e.code !== e.PERMISSION_DENIED && setProblem("Waiting for GPS… go outside or near a window."),
      { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 },
    );
    // Android gives motion data without asking, so the angle check runs from the start. iPhone
    // only asks during a tap: there it starts with the "Start recording" tap (see record()).
    if (!needsMotionPermission()) window.addEventListener("devicemotion", onMotion.current);
    keepAwake();
    setPhase("align");
  }, [keepAwake]);

  // One stable listener (so it can be removed), throttled: no need to re-render 60 times a second.
  const lastTilt = useRef(0);
  const phoneUp = useRef<PhoneUp | null>(null);
  const onMotion = useRef((e: DeviceMotionEvent) => {
    const g = e.accelerationIncludingGravity;
    if (!g || g.x == null || g.y == null || g.z == null) return;
    const now = performance.now();
    if (now - lastTilt.current < 300) return;
    lastTilt.current = now;
    const t = checkTilt({ x: g.x, y: g.y, z: g.z });
    phoneUp.current = t?.up ?? null;
    setTilt(t);
  });

  // The <video> preview only exists from the align screen on, so attach the camera then.
  useEffect(() => {
    if ((phase === "align" || phase === "recording") && video.current && stream.current) {
      video.current.srcObject = stream.current;
    }
  }, [phase]);

  function startSegment() {
    const r = new MediaRecorder(stream.current!, { mimeType: format.current!.mime, videoBitsPerSecond: BITRATE });
    const chunks: Blob[] = [];
    const idx = seg.current.idx;
    r.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    r.onstart = () => (seg.current.start = Date.now());
    r.onstop = async () => {
      const start = seg.current.start;
      const startedAt = new Date(start).toISOString();
      const points = gpsLog.current
        .filter((p) => p.t >= start - PRE_ROLL_MS)
        .map((p) => ({ ...p, t: p.t - start }));
      await putSegment({
        key: `${driveId.current}/${idx}`, driveId: driveId.current!, idx, startedAt,
        ext: format.current!.ext, mime: format.current!.mime,
        video: new Blob(chunks, { type: format.current!.mime }),
        gps: { started_at: startedAt, points, phone_up: phoneUp.current },
      });
      kick();
      if (recording.current) {
        seg.current.idx += 1;
        startSegment();
      }
    };
    r.start(1000); // hand over data every second, so a crash loses at most the last second in memory
    rec.current = r;
    timer.current = setTimeout(() => r.state === "recording" && r.stop(), SEGMENT_MS);
  }

  async function record() {
    // iPhone: the motion popup is only allowed during a tap, so ask here (first thing in the tap).
    if (needsMotionPermission()) {
      const DME = DeviceMotionEvent as unknown as { requestPermission: () => Promise<string> };
      DME.requestPermission()
        .then((r) => r === "granted" && window.addEventListener("devicemotion", onMotion.current))
        .catch(() => {}); // refused: record without the angle check
    }
    keepAwake();
    try {
      const r = await fetch("/api/drives", { method: "POST", body: JSON.stringify({ device: navigator.userAgent }) });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error);
      driveId.current = d.id;
      setDrive({ id: d.id, status: "uploading", boards_found: 0 });
    } catch {
      return setProblem("Could not reach the server. Check your internet and try again.");
    }
    recording.current = true;
    seg.current = { idx: 0, start: 0 };
    setElapsed(0);
    startSegment();
    setPhase("recording");
  }

  async function stop() {
    recording.current = false;
    if (timer.current) clearTimeout(timer.current);
    if (rec.current?.state === "recording") rec.current.stop();
    stream.current?.getTracks().forEach((t) => t.stop());
    if (watchId.current != null) navigator.geolocation.clearWatch(watchId.current);
    window.removeEventListener("devicemotion", onMotion.current);
    wakeLock.current?.release().catch(() => {});
    setPhase("stopped");
    fetch(`/api/drives/${driveId.current}/finish`, { method: "POST" }).catch(() => {});
  }

  useEffect(() => {
    if (phase !== "recording") return;
    const t = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [phase]);

  const gpsReady = !!fix && fix.coords.accuracy <= GPS_OK_M;
  const angleOk = tilt === null || tilt.ok; // no motion sensor: don't block
  const mmss = `${Math.floor(elapsed / 60)}:${String(elapsed % 60).padStart(2, "0")}`;

  if (phase === "checking") return null;

  if (phase === "unsupported" || phase === "intro") {
    return (
      <div className="mx-auto max-w-md space-y-4 p-6">
        <h1 className="font-display text-4xl leading-none tracking-tight">Record a <em>drive</em></h1>
        {phase === "intro" && (
          <>
            <PermissionSetup onReady={onPermissions} />
            <Link href="/guide" className="block text-center text-sm text-ink underline underline-offset-4">How to film (1 minute read)</Link>
          </>
        )}
        {problem && <p className="rounded-xl bg-red-50 p-3 text-red-800 ring-1 ring-red-100">{problem}</p>}
        <UploadStatus upload={upload} />
      </div>
    );
  }

  if (phase === "stopped") {
    return (
      <div className="mx-auto max-w-md space-y-4 p-6">
        <h1 className="text-xl font-semibold">Drive recorded</h1>
        <UploadStatus upload={upload} />
        {upload.pending > 0 && <p className="font-medium">Keep this page open until the upload reaches 100%.</p>}
        {drive && (
          <p>
            {drive.status === "done" ? <>Done: <b>{drive.boards_found}</b> boards found. <Link href="/map" className="underline underline-offset-4">See the map</Link></>
              : drive.status === "failed" ? "Processing failed. We'll look into it."
              : upload.pending > 0 ? "Processing starts as each part finishes uploading." : "Processing… new boards appear on the map as they are found."}
          </p>
        )}
      </div>
    );
  }

  // align + recording: full-screen camera with the guide overlay
  const ready = gpsReady; // the angle is only a hint: a slightly skewed video still works
  const rot = tilt?.uiRot ?? 0;
  // overlay turned to match how the phone is held (rotation lock keeps the page portrait)
  const overlay: React.CSSProperties = rot
    ? { position: "absolute", top: "50%", left: "50%", width: "100dvh", height: "100dvw", transform: `translate(-50%, -50%) rotate(${rot}deg)` }
    : { position: "absolute", inset: 0 };
  return (
    <div className="fixed inset-0 z-20 bg-black">
      <video ref={video} autoPlay playsInline muted className="absolute inset-0 h-full w-full object-cover" />
      <div style={overlay}>
      {/* guide: horizon around the middle, car hood along the bottom edge */}
      <div className={`pointer-events-none absolute inset-3 rounded-lg border-4 ${phase === "recording" ? "border-red-500/70" : ready ? (angleOk ? "border-green-500" : "border-green-500/60") : "border-amber-400"}`}>
        {/* only once we know how the phone is held (iPhone: after the first tap); before that,
            nothing on screen depends on orientation */}
        {tilt && (
          <>
            <div className="absolute inset-x-0 top-[45%] border-t-2 border-dashed border-white/70">
              <span className="ml-2 text-xs text-white/80">horizon about here</span>
            </div>
            <div className="absolute inset-x-0 bottom-0 h-[12%] bg-white/10">
              <span className="ml-2 text-xs text-white/80">car hood here (or just below)</span>
            </div>
          </>
        )}
      </div>

      <div className="absolute inset-x-0 top-4 flex flex-col items-center gap-1 text-sm">
        {phase === "recording" && <span className="rounded bg-red-600 px-3 py-1 font-mono text-white">● REC {mmss}</span>}
        <span className={`rounded px-3 py-1 ${gpsReady ? "bg-green-700" : "bg-amber-600"} text-white`}>
          {fix ? `GPS ±${Math.round(fix.coords.accuracy)} m${gpsReady ? "" : " (waiting for better signal)"}` : "Waiting for GPS…"}
        </span>
        {tilt && !tilt.ok && <span className="rounded bg-black/60 px-3 py-1 text-white">{tilt.msg}</span>}
        {problem && <span className="rounded bg-red-700 px-3 py-1 text-white">{problem}</span>}
        {phase === "recording" && upload.pending > 0 && (
          <span className="rounded bg-black/60 px-3 py-1 text-white">
            Uploading in background{upload.progress != null ? ` ${Math.round(upload.progress * 100)}%` : ""}
          </span>
        )}
      </div>

      <div className={`absolute inset-x-0 flex justify-center ${tilt ? "bottom-8" : "top-1/2 -translate-y-1/2"}`}>
        {phase === "align" ? (
          <button onClick={record} disabled={!ready}
            className="rounded-full bg-red-600 px-10 py-5 text-lg font-bold text-white shadow-lg disabled:bg-neutral-500">
            {ready ? "Start recording" : "Waiting for GPS…"}
          </button>
        ) : (
          <button onClick={stop} className="rounded-full bg-white px-10 py-5 text-lg font-bold text-red-700 shadow-lg">Stop</button>
        )}
      </div>
      </div>
    </div>
  );
}

function UploadStatus({ upload }: { upload: UploadState }) {
  if (!upload.pending && !upload.error) return null;
  return (
    <div className="rounded-xl bg-wash p-3 text-sm ring-1 ring-line">
      {upload.pending > 0 && (
        <div>
          Uploading {upload.pending} part{upload.pending === 1 ? "" : "s"}
          {upload.progress != null && ` (current: ${Math.round(upload.progress * 100)}%)`}
          <div className="mt-1 h-2 rounded-full bg-line">
            <div className="h-2 rounded-full bg-ink" style={{ width: `${Math.round((upload.progress ?? 0) * 100)}%` }} />
          </div>
        </div>
      )}
      {upload.error && <p className="mt-1 text-red-700">{upload.error}</p>}
    </div>
  );
}
