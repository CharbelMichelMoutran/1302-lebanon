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

const SEGMENT_MS = 2 * 60 * 1000;   // free Supabase plan: 50 MB per file
const BITRATE = 3_000_000;           // ~45 MB per 2-minute segment at 1080p
const GPS_OK_M = 30;                 // need a fix at least this accurate to start
const PRE_ROLL_MS = 3000;            // GPS fixes from just before a segment, for interpolation

type Phase = "unsupported" | "intro" | "align" | "recording" | "stopped";
type Tilt = { ok: boolean; msg: string } | null;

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

/** Lenient angle check from the gravity vector. In landscape, gravity runs along the phone's
 *  long (x) axis. Pointing at the sky or the dashboard puts gravity on z (through the screen);
 *  a tilted horizon puts it on y. Slightly skewed is fine: only clear problems are flagged. */
function checkTilt(g: { x: number; y: number; z: number }, landscape: boolean): Tilt {
  if (!landscape) return { ok: false, msg: "Turn the phone sideways (landscape)" };
  const n = Math.hypot(g.x, g.y, g.z) || 9.81;
  if (Math.abs(g.z) / n > 0.6) return { ok: false, msg: "Point the camera at the road ahead, not up or down" };
  if (Math.abs(g.y) / n > 0.45) return { ok: false, msg: "Straighten the phone: the horizon is tilted" };
  return { ok: true, msg: "Angle looks good" };
}

export default function Recorder() {
  const [phase, setPhase] = useState<Phase>("intro");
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

  // Must run inside a tap: iPhone only shows permission prompts for a user gesture.
  async function start() {
    setProblem(null);
    try {
      // iPhone needs explicit permission for motion sensors; Android grants it silently.
      const DME = DeviceMotionEvent as unknown as { requestPermission?: () => Promise<string> };
      if (DME.requestPermission) await DME.requestPermission().catch(() => "denied");

      stream.current = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 }, height: { ideal: 1080 }, frameRate: { ideal: 30 } },
      });

      watchId.current = navigator.geolocation.watchPosition(
        (p) => {
          setFix(p);
          gpsLog.current.push({
            t: p.timestamp, lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy,
            heading: p.coords.heading ?? null, speed: p.coords.speed ?? null,
          });
        },
        (e) => setProblem(e.code === e.PERMISSION_DENIED
          ? "Location is blocked. Allow location for this site in your browser settings, then reload."
          : "Waiting for GPS… go outside or near a window."),
        { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 },
      );

      window.addEventListener("devicemotion", onMotion.current);
      await keepAwake();
      setPhase("align");
    } catch (e) {
      const name = (e as Error).name;
      setProblem(name === "NotAllowedError"
        ? "Camera is blocked. Allow camera for this site in your browser settings, then reload."
        : `Could not start the camera (${name}).`);
    }
  }

  // One stable listener (so it can be removed), throttled: no need to re-render 60 times a second.
  const lastTilt = useRef(0);
  const onMotion = useRef((e: DeviceMotionEvent) => {
    const g = e.accelerationIncludingGravity;
    if (!g || g.x == null || g.y == null || g.z == null) return;
    const now = performance.now();
    if (now - lastTilt.current < 300) return;
    lastTilt.current = now;
    setTilt(checkTilt({ x: g.x, y: g.y, z: g.z }, window.innerWidth > window.innerHeight));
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
        gps: { started_at: startedAt, points },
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

  if (phase === "unsupported" || phase === "intro") {
    return (
      <div className="mx-auto max-w-md space-y-4 p-6">
        <h1 className="text-xl font-semibold">Record a drive</h1>
        {phase === "intro" && (
          <>
            <p>Mount the phone on the windshield, sideways, camera facing the road. Then tap start.</p>
            <p className="text-sm text-neutral-600">The phone will ask for camera, location and motion access. Tap “Allow” each time.</p>
            <button onClick={start} className="w-full rounded-xl bg-blue-700 py-4 text-lg font-semibold text-white">Start camera</button>
            <Link href="/guide" className="block text-center text-sm text-blue-700 underline">How to film (1 minute read)</Link>
          </>
        )}
        {problem && <p className="rounded bg-red-50 p-3 text-red-800">{problem}</p>}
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
            {drive.status === "done" ? <>Done: <b>{drive.boards_found}</b> boards found. <Link href="/" className="text-blue-700 underline">See the map</Link></>
              : drive.status === "failed" ? "Processing failed. We'll look into it."
              : upload.pending > 0 ? "Processing starts as each part finishes uploading." : "Processing… new boards appear on the map as they are found."}
          </p>
        )}
      </div>
    );
  }

  // align + recording: full-screen camera with the guide overlay
  const ready = gpsReady && angleOk;
  return (
    <div className="fixed inset-0 z-20 bg-black">
      <video ref={video} autoPlay playsInline muted className="absolute inset-0 h-full w-full object-cover" />
      {/* guide: horizon around the middle, car hood along the bottom edge */}
      <div className={`pointer-events-none absolute inset-3 rounded-lg border-4 ${phase === "recording" ? (angleOk ? "border-red-500/70" : "border-amber-400") : ready ? "border-green-500" : "border-amber-400"}`}>
        <div className="absolute inset-x-0 top-[45%] border-t-2 border-dashed border-white/70">
          <span className="ml-2 text-xs text-white/80">horizon about here</span>
        </div>
        <div className="absolute inset-x-0 bottom-0 h-[12%] bg-white/10">
          <span className="ml-2 text-xs text-white/80">car hood here (or just below)</span>
        </div>
      </div>

      <div className="absolute inset-x-0 top-4 flex flex-col items-center gap-1 text-sm">
        {phase === "recording" && <span className="rounded bg-red-600 px-3 py-1 font-mono text-white">● REC {mmss}</span>}
        <span className={`rounded px-3 py-1 ${gpsReady ? "bg-green-700" : "bg-amber-600"} text-white`}>
          {fix ? `GPS ±${Math.round(fix.coords.accuracy)} m${gpsReady ? "" : " (waiting for better signal)"}` : "Waiting for GPS…"}
        </span>
        {tilt && !tilt.ok && <span className="rounded bg-amber-600 px-3 py-1 text-white">{tilt.msg}</span>}
        {problem && <span className="rounded bg-red-700 px-3 py-1 text-white">{problem}</span>}
        {phase === "recording" && upload.pending > 0 && (
          <span className="rounded bg-black/60 px-3 py-1 text-white">
            Uploading in background{upload.progress != null ? ` ${Math.round(upload.progress * 100)}%` : ""}
          </span>
        )}
      </div>

      <div className="absolute inset-x-0 bottom-8 flex justify-center">
        {phase === "align" ? (
          <button onClick={record} disabled={!ready}
            className="rounded-full bg-red-600 px-10 py-5 text-lg font-bold text-white shadow-lg disabled:bg-neutral-500">
            {ready ? "Start recording" : gpsReady ? "Fix the phone angle" : "Waiting for GPS…"}
          </button>
        ) : (
          <button onClick={stop} className="rounded-full bg-white px-10 py-5 text-lg font-bold text-red-700 shadow-lg">Stop</button>
        )}
      </div>
    </div>
  );
}

function UploadStatus({ upload }: { upload: UploadState }) {
  if (!upload.pending && !upload.error) return null;
  return (
    <div className="rounded bg-neutral-100 p-3 text-sm">
      {upload.pending > 0 && (
        <div>
          Uploading {upload.pending} part{upload.pending === 1 ? "" : "s"}
          {upload.progress != null && ` (current: ${Math.round(upload.progress * 100)}%)`}
          <div className="mt-1 h-2 rounded bg-neutral-300">
            <div className="h-2 rounded bg-blue-700" style={{ width: `${Math.round((upload.progress ?? 0) * 100)}%` }} />
          </div>
        </div>
      )}
      {upload.error && <p className="mt-1 text-red-700">{upload.error}</p>}
    </div>
  );
}
