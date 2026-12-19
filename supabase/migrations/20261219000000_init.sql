-- Initial schema: drives -> segments -> sightings -> boards (+ flags for Decree 1302 later).
-- A board is one physical structure. Every pass of a car past it is a sighting.
-- An ad change is a new sighting on the same board, never a new board.

create extension if not exists postgis;

-- One recording session from the in-browser recorder.
create table drives (
  id            uuid primary key default gen_random_uuid(),
  created_at    timestamptz not null default now(),
  status        text not null default 'uploading'
                check (status in ('uploading', 'processing', 'done', 'failed')),
  device        text,              -- user agent, for debugging capture problems
  boards_found  int not null default 0,
  error         text
);

-- The recorder cuts drives into ~5-minute segments; each one is uploaded and processed on its own,
-- so a crash or a dropped connection loses at most one segment.
create table segments (
  id          uuid primary key default gen_random_uuid(),
  drive_id    uuid not null references drives(id) on delete cascade,
  idx         int not null,                 -- 0, 1, 2... in recording order
  started_at  timestamptz not null,         -- wall clock of the first video frame
  video_path  text not null,                -- object in the private 'uploads' bucket
  gps_path    text not null,                -- JSON GPS log in the same bucket
  status      text not null default 'uploading'
              check (status in ('uploading', 'uploaded', 'processing', 'done', 'failed')),
  error       text,
  unique (drive_id, idx)
);

create table boards (
  id              uuid primary key default gen_random_uuid(),
  created_at      timestamptz not null default now(),
  -- v1: car GPS at the frame where the box was largest (no offset). v2: triangulated.
  location        geography(point, 4326) not null,
  side            text check (side in ('left', 'right')),
  first_seen      timestamptz,
  last_seen       timestamptz,
  sighting_count  int not null default 0,
  status          text not null default 'active'
                  check (status in ('active', 'possibly_removed', 'possible_duplicate')),
  visible         boolean not null default true,   -- weak tracks are stored but hidden
  cover_crop_path text                             -- newest wide crop, shown in the popup
);

create index boards_location_idx on boards using gist (location);
create index boards_last_seen_idx on boards (last_seen);

create table sightings (
  id            uuid primary key default gen_random_uuid(),
  board_id      uuid not null references boards(id) on delete cascade,
  drive_id      uuid not null references drives(id) on delete cascade,
  segment_id    uuid references segments(id) on delete cascade,
  seen_at       timestamptz not null,              -- time of the best (largest-box) frame
  location      geography(point, 4326) not null,   -- car position at that frame
  heading_deg   real,                              -- travel direction, 0 = north
  side          text check (side in ('left', 'right')),
  mean_conf     real,
  n_frames      int,
  box_height    real,   -- best box height / frame height: separates high banners from low posters
  crop_path     text,   -- wide crop (box + surroundings) in the public 'photos' bucket
  frame_paths   text[], -- up to 8 evenly spaced full frames
  -- every frame of the track: [{t, lat, lon, acc, heading, box: [x1,y1,x2,y2], conf}, ...]
  -- kept so triangulation (v2) can run later without refilming
  frames        jsonb not null default '[]'
);

create index sightings_board_idx on sightings (board_id);
create index sightings_drive_idx on sightings (drive_id);
create index sightings_location_idx on sightings using gist (location);

-- Possible violations of Decree 1302, filled by the rules engine later. Empty for now.
create table flags (
  id          uuid primary key default gen_random_uuid(),
  board_id    uuid not null references boards(id) on delete cascade,
  article     text not null,         -- e.g. '4-4'
  status      text not null default 'needs_review'
              check (status in ('needs_review', 'confirmed', 'dismissed')),
  details     jsonb,
  created_at  timestamptz not null default now()
);

-- Keep board summary columns in sync with its sightings, and delete boards left with none
-- (e.g. after a drive is deleted from the dashboard).
create function refresh_board(b uuid) returns void language plpgsql as $$
begin
  if not exists (select 1 from sightings where board_id = b) then
    delete from boards where id = b;
    return;
  end if;
  update boards set
    first_seen     = s.first_seen,
    last_seen      = s.last_seen,
    sighting_count = s.n,
    cover_crop_path = s.newest_crop
  from (
    select min(seen_at) as first_seen, max(seen_at) as last_seen, count(*) as n,
           (array_agg(crop_path order by seen_at desc))[1] as newest_crop
    from sightings where board_id = b
  ) s
  where id = b;
end $$;

create function sightings_changed() returns trigger language plpgsql as $$
begin
  if tg_op in ('INSERT', 'UPDATE') then perform refresh_board(new.board_id); end if;
  if tg_op in ('DELETE', 'UPDATE') then perform refresh_board(old.board_id); end if;
  return null;
end $$;

create trigger sightings_refresh_board
after insert or update or delete on sightings
for each row execute function sightings_changed();

-- Map query: visible boards in the current view, optionally filtered by last-seen date range.
create function boards_in_view(
  min_lon double precision, min_lat double precision,
  max_lon double precision, max_lat double precision,
  seen_after timestamptz default null, seen_before timestamptz default null
) returns table (
  id uuid, lon double precision, lat double precision,
  first_seen timestamptz, last_seen timestamptz, sighting_count int,
  status text, cover_crop_path text
) language sql stable as $$
  select b.id, st_x(b.location::geometry), st_y(b.location::geometry),
         b.first_seen, b.last_seen, b.sighting_count, b.status, b.cover_crop_path
  from boards b
  where b.visible
    and b.location::geometry && st_makeenvelope(min_lon, min_lat, max_lon, max_lat, 4326)
    and (seen_after is null or b.last_seen >= seen_after)
    and (seen_before is null or b.last_seen <= seen_before)
$$;

-- Access: the map is public and read-only. All writes go through the worker or Next.js
-- server routes using the service-role key, which bypasses RLS.
alter table drives    enable row level security;
alter table segments  enable row level security;
alter table boards    enable row level security;
alter table sightings enable row level security;
alter table flags     enable row level security;

create policy "public read drives"    on drives    for select using (true);
create policy "public read boards"    on boards    for select using (visible);
create policy "public read sightings" on sightings for select
  using (exists (select 1 from boards b where b.id = board_id and b.visible));

-- Live updates on the map and on the upload status screen.
alter publication supabase_realtime add table boards, drives;

-- Storage: raw uploads are private; photos (crops + frames) are public.
insert into storage.buckets (id, name, public) values
  ('uploads', 'uploads', false),
  ('photos',  'photos',  true);
