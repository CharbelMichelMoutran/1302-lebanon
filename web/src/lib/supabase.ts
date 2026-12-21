import { createClient } from "@supabase/supabase-js";

// Browser client with the public anon key: it can only read what Row Level Security allows
// (visible boards and their sightings). All writes go through server routes or the worker.
export const supabase = createClient(
  process.env.NEXT_PUBLIC_SUPABASE_URL!,
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
);

export const photoUrl = (path: string) =>
  `${process.env.NEXT_PUBLIC_SUPABASE_URL}/storage/v1/object/public/photos/${path}`;

export type Board = {
  id: string;
  lon: number;
  lat: number;
  first_seen: string;
  last_seen: string;
  sighting_count: number;
  status: "active" | "possible_duplicate";
  cover_crop_path: string | null;
  // stage 2: Astra's description of the newest classified sighting, and the map colour
  attributes: Attributes | null;
  verdict: "violation" | "clear" | "pending";
  articles: string[]; // open flags, e.g. "1302 Art. 4-4"
};

// Fixed choices defined in worker/pipeline/attributes.py; reason is one free sentence.
export type Attributes = Record<string, string> & { reason?: string };

export type Sighting = {
  id: string;
  seen_at: string;
  crop_path: string | null;
  frame_paths: string[] | null;
  crop_box: [number, number, number, number] | null; // box inside the crop, as fractions
  attributes: Attributes | null;
};

export type Flag = { article: string; status: string; details: { reason: string; tag?: "political" | "religious" | null } | null };

export const VERDICT_COLOR: Record<Board["verdict"], string> = {
  violation: "#d92d20", // red: possible violation, needs review
  clear: "#2563eb",     // blue: no violation found in the articles we can check
  pending: "#9aa4ae",   // grey: not classified yet
};
