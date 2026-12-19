import { NextResponse } from "next/server";
import { admin } from "@/lib/server/admin";

// The user tapped stop. The drive becomes 'done' once every segment is also processed.
export async function POST(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const { error } = await admin.from("drives").update({ finished_at: new Date().toISOString() }).eq("id", id);
  if (error) return NextResponse.json({ error: error.message }, { status: 500 });
  await admin.rpc("finish_drive_if_complete", { d: id });
  return NextResponse.json({ ok: true });
}
