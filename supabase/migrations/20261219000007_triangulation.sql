-- Location v2 (triangulation) + matching fixes.
--
-- sightings.location stays the CAR position at the frame where the box was largest (v1). Matching
-- uses it on every drive, so a board compares like with like whether or not triangulation worked.
-- sightings.board_location is the triangulated position of the board itself (null = rays didn't
-- cross reliably). boards.location, what the map shows, is the average of all triangulated
-- sightings (more drives = more precise), or the newest car position if none triangulated.

alter table sightings
  add column board_location geography(point, 4326),
  add column loc_rms_m real,     -- mean distance of the rays from the triangulated point
  add column loc_dist_m real;    -- distance from the nearest car position

create or replace function refresh_board(b uuid) returns void language plpgsql as $$
begin
  if not exists (select 1 from sightings where board_id = b) then
    delete from boards where id = b;
    return;
  end if;
  update boards set
    first_seen      = s.first_seen,
    last_seen       = s.last_seen,
    sighting_count  = s.n,
    cover_crop_path = s.newest_crop,
    attributes      = s.newest_attributes,
    location        = coalesce(s.tri, s.newest_car)
  from (
    select min(seen_at) as first_seen, max(seen_at) as last_seen, count(*) as n,
           (array_agg(crop_path order by seen_at desc))[1] as newest_crop,
           (array_agg(attributes order by seen_at desc) filter (where attributes is not null))[1] as newest_attributes,
           (array_agg(location order by seen_at desc))[1] as newest_car,
           st_setsrid(st_makepoint(avg(st_x(board_location::geometry)), avg(st_y(board_location::geometry))), 4326)::geography as tri
    from sightings where board_id = b
  ) s
  where id = b;
end $$;

-- Matching candidates: boards whose newest sighting's CAR position is near the given points.
-- Also returns that sighting's drive, so a segment doesn't mark boards from its own drive (seen in
-- a neighbouring segment) as "possibly removed".
drop function boards_near_points(double precision[], double precision[], double precision);
create function boards_near_points(
  lons double precision[], lats double precision[], radius_m double precision
) returns table (
  id uuid, lon double precision, lat double precision, status text,
  side text, heading_deg real, box_height real, crop_path text, crop_box real[], drive_id uuid
) language sql stable as $$
  with pts as (
    select st_setsrid(st_makepoint(x, y), 4326)::geography as g
    from unnest(lons, lats) as u(x, y)
  )
  select b.id, st_x(s.location::geometry), st_y(s.location::geometry), b.status,
         s.side, s.heading_deg, s.box_height, s.crop_path, s.crop_box, s.drive_id
  from boards b
  cross join lateral (
    select location, side, heading_deg, box_height, crop_path, crop_box, drive_id from sightings
    where board_id = b.id order by seen_at desc limit 1
  ) s
  where b.visible
    and exists (select 1 from pts where st_dwithin(s.location, pts.g, radius_m))
$$;

-- "Possibly removed" becomes "removed": the newest drive is the truth. A board a new drive passed
-- but didn't see leaves the public map (the read policy hides it, so every map query and count
-- skips it), but stays in the table as a matching candidate: seen again later, it becomes
-- 'active' again with its history intact.
alter table boards drop constraint boards_status_check;
update boards set status = 'removed' where status = 'possibly_removed';
alter table boards add constraint boards_status_check check (status in ('active', 'removed', 'possible_duplicate'));
drop policy "public read boards" on boards;
create policy "public read boards" on boards for select using (visible and status <> 'removed');
