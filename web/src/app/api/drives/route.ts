import { NextResponse } from "next/server";
import { admin } from "@/lib/server/admin";

// Start of a recording: one drive row. Open to anyone with the link for now (agreed v1).
export async function POST(req: Request) {
  const { device } = await req.json().catch(() => ({}));
  const { data, error } = await admin
    .from("drives")
    .insert({ device: String(device ?? "").slice(0, 300) })
    .select("id")
    .single();
  if (error) return NextResponse.json({ error: error.message }, { status: 500 });
  return NextResponse.json(data);
}
