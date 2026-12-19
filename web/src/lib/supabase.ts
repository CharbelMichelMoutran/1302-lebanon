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
  status: "active" | "possibly_removed" | "possible_duplicate";
  cover_crop_path: string | null;
};

export type Sighting = {
  id: string;
  seen_at: string;
  crop_path: string | null;
  frame_paths: string[] | null;
};
