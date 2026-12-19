// Background upload queue: one segment at a time, oldest first, retried until it succeeds.
// The video goes with tus (resumable, 6 MB chunks): if the connection drops at 80%, it
// continues from 80% instead of restarting. Supabase Storage speaks tus natively.

import * as tus from "tus-js-client";
import { supabase } from "@/lib/supabase";
import { PendingSegment, deleteSegment, pendingSegments, putSegment } from "./store";

export type UploadState = { pending: number; current?: string; progress?: number; error?: string };

const URL_ = process.env.NEXT_PUBLIC_SUPABASE_URL!;
const ANON = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!;

async function post(path: string, body?: unknown) {
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

function tusUpload(seg: PendingSegment, onProgress: (p: number) => void): Promise<void> {
  return new Promise((resolve, reject) => {
    const up = new tus.Upload(seg.video, {
      endpoint: `${URL_}/storage/v1/upload/resumable`,
      retryDelays: [0, 3000, 5000, 10000, 20000, 30000, 60000],
      headers: { authorization: `Bearer ${ANON}`, apikey: ANON, "x-upsert": "false" },
      uploadDataDuringCreation: true,
      removeFingerprintOnSuccess: true,
      chunkSize: 6 * 1024 * 1024, // Supabase requires exactly 6 MB chunks
      metadata: { bucketName: "uploads", objectName: seg.videoPath!, contentType: seg.mime, cacheControl: "3600" },
      fingerprint: async () => `segment-${seg.key}`, // stable across page reloads, so uploads resume
      onProgress: (sent, total) => onProgress(sent / total),
      onError: reject,
      onSuccess: () => resolve(),
    });
    up.findPreviousUploads().then((prev) => {
      if (prev.length) up.resumeFromPreviousUpload(prev[0]);
      up.start();
    });
  });
}

async function uploadOne(seg: PendingSegment, onProgress: (p: number) => void) {
  if (!seg.segmentId) {
    const r = await post("/api/segments", { driveId: seg.driveId, idx: seg.idx, startedAt: seg.startedAt, ext: seg.ext });
    Object.assign(seg, { segmentId: r.id, videoPath: r.video_path, gpsPath: r.gps_path });
    await putSegment(seg);
  }
  const gps = await supabase.storage
    .from("uploads")
    .upload(seg.gpsPath!, new Blob([JSON.stringify(seg.gps)], { type: "application/json" }), { upsert: false });
  if (gps.error && !/exists/i.test(gps.error.message)) throw gps.error;
  try {
    await tusUpload(seg, onProgress);
  } catch (e) {
    // an earlier attempt may have finished the upload just before the connection dropped
    if (!/409|already exists/i.test(String(e))) throw e;
  }
  await post(`/api/segments/${seg.segmentId}/uploaded`);
  await deleteSegment(seg.key);
}

let running = false;

/** Drain the queue; call again whenever a segment is added or the phone comes back online. */
export async function drain(onState: (s: UploadState) => void) {
  if (running) return;
  running = true;
  try {
    for (;;) {
      const queue = await pendingSegments();
      onState({ pending: queue.length });
      if (!queue.length) return;
      const seg = queue[0];
      try {
        await uploadOne(seg, (p) => onState({ pending: queue.length, current: seg.key, progress: p }));
      } catch (e) {
        onState({ pending: queue.length, error: navigator.onLine ? String(e) : "No internet. Uploads will continue when you are back online." });
        await new Promise((r) => setTimeout(r, 15000));
      }
    }
  } finally {
    running = false;
  }
}
