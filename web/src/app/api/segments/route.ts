import { NextResponse } from "next/server";
import { admin } from "@/lib/server/admin";

// Register a segment before uploading it; returns where in Storage the phone should put
// the video and the GPS log. Re-registering the same (drive, idx) returns the same row,
// so a retry after a dropped connection never creates duplicates.
export async function POST(req: Request) {
  const { driveId, idx, startedAt, ext } = await req.json();
  if (typeof driveId !== "string" || !Number.isInteger(idx) || !["mp4", "webm"].includes(ext)) {
    return NextResponse.json({ error: "bad request" }, { status: 400 });
  }
  const base = `drives/${driveId}/${String(idx).padStart(3, "0")}`;
  const { data, error } = await admin
    .from("segments")
    .upsert(
      { drive_id: driveId, idx, started_at: startedAt, video_path: `${base}.${ext}`, gps_path: `${base}.gps.json` },
      { onConflict: "drive_id,idx" },
    )
    .select("id, video_path, gps_path")
    .single();
  if (error) return NextResponse.json({ error: error.message }, { status: 500 });
  return NextResponse.json(data);
}
