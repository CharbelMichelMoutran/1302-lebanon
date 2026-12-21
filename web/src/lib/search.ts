// Natural-language search: /api/search turns the user's words into this Filter (Astra, strict
// JSON schema limited to our own field values), and the map applies it to the boards in code.
// The model never writes SQL or touches the database: it can only pick from known values.

import labels from "@/lib/attributes.json";
import type { Board } from "@/lib/supabase";

export const FIELDS = ["structure", "mounted_on", "content", "condition", "location"] as const;
export type Field = (typeof FIELDS)[number];

export type Filter = Record<Field, string[]> & {
  verdict: Board["verdict"][];
  articles: string[];
  area: string;        // place name as the user wrote it ("" = anywhere); matched to our area index
  seen_after: string;  // YYYY-MM-DD or ""
  seen_before: string;
  summary: string;     // short English description shown as a chip, e.g. "Ads on utility poles in Jounieh"
};

const ATTRS = labels.attributes as Record<string, { question: string; choices: Record<string, string> }>;

const strings = (values: string[]) => ({ type: "array", items: { type: "string", enum: values } });

// JSON schema sent to the model: every field required, empty list / "" = no constraint.
export const FILTER_SCHEMA = {
  type: "object",
  properties: {
    ...Object.fromEntries(FIELDS.map((f) => [f, strings(Object.keys(ATTRS[f].choices))])),
    verdict: strings(["violation", "clear", "pending"]),
    articles: strings(labels.articles),
    area: { type: "string" },
    seen_after: { type: "string" },
    seen_before: { type: "string" },
    summary: { type: "string" },
  },
  required: [...FIELDS, "verdict", "articles", "area", "seen_after", "seen_before", "summary"],
  additionalProperties: false,
};

export const SEARCH_PROMPT = `You turn a municipal employee's search request into filters for a map of roadside
displays in Lebanon. Use only the allowed values. Leave a list empty when the request says nothing
about that field. "illegal", "violation" or "breaking the law" means verdict = violation (or the
specific articles if named). "unipole" -> structure unipole; "poster on an electricity pole" ->
structure attached_display AND mounted_on utility_pole; "traffic sign" -> structure traffic_sign.
Put any place name (town, district, governorate) in "area", spelled as written. Dates as YYYY-MM-DD.
"summary" is a short English description of the filter. Never write "illegal" in it: say
"possible violations" instead (these are candidates for human review, not legal findings).

Allowed values:
${FIELDS.map((f) => `- ${f}: ` + Object.entries(ATTRS[f].choices).map(([k, d]) => `${k} (${d})`).join("; ")).join("\n")}
- verdict: violation (possible violation of a checked article), clear (no violation found), pending (not classified)
- articles: ${labels.articles.join("; ")}`;

export function matches(b: Board, f: Filter): boolean {
  for (const k of FIELDS) {
    if (f[k].length && !f[k].includes(b.attributes?.[k] ?? "")) return false;
  }
  if (f.verdict.length && !f.verdict.includes(b.verdict)) return false;
  if (f.articles.length && !f.articles.some((a) => b.articles?.includes(a))) return false;
  if (f.seen_after && b.last_seen < f.seen_after) return false;
  if (f.seen_before && b.last_seen.slice(0, 10) > f.seen_before) return false;
  return true;
}
