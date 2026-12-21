import { NextResponse } from "next/server";
import OpenAI from "openai";
import { FILTER_SCHEMA, SEARCH_PROMPT } from "@/lib/search";

// Natural-language search -> Filter (see lib/search.ts). Server-side so the OpenAI key never
// reaches the browser. Meant for logged-in users once login exists (agreed 2026-12-19).
let client: OpenAI | null = null; // created on first use: the build has no key
const MODEL = process.env.SEARCH_MODEL ?? "gpt-6.3-astra";

export async function POST(req: Request) {
  const { q } = await req.json().catch(() => ({}));
  const query = String(q ?? "").trim().slice(0, 300);
  if (!query) return NextResponse.json({ error: "empty query" }, { status: 400 });
  try {
    client ??= new OpenAI();
    const resp = await client.responses.create({
      model: MODEL,
      reasoning: { effort: "low" },
      input: [
        { role: "system", content: SEARCH_PROMPT + `\nToday is ${new Date().toISOString().slice(0, 10)}.` },
        { role: "user", content: query },
      ],
      text: { format: { type: "json_schema", name: "filter", schema: FILTER_SCHEMA, strict: true } },
    });
    return NextResponse.json(JSON.parse(resp.output_text));
  } catch (e) {
    console.error("search failed", e);
    return NextResponse.json({ error: "search failed" }, { status: 502 });
  }
}
