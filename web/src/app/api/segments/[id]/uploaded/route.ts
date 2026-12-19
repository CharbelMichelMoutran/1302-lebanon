import { NextResponse } from "next/server";
import { admin } from "@/lib/server/admin";
import { runWorker } from "@/lib/server/cloudrun";

// Both files of a segment are in Storage: mark it and start the worker on it.
export async function POST(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const { data, error } = await admin
    .from("segments")
    .update({ status: "uploaded" })
    .eq("id", id)
    .eq("status", "uploading") // only the first call queues work
    .select("id");
  if (error) return NextResponse.json({ error: error.message }, { status: 500 });
  if (data.length) {
    try {
      await runWorker(id);
    } catch (e) {
      console.error("could not start worker", e);
      await admin.from("segments").update({ status: "failed", error: "could not start worker" }).eq("id", id);
      return NextResponse.json({ error: "could not start processing" }, { status: 502 });
    }
  }
  return NextResponse.json({ ok: true });
}
