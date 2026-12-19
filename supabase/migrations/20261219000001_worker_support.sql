-- Support for the processing worker.

-- Set by the recorder when the user taps stop. A drive is 'done' once it is finished
-- AND every segment is processed (segments upload while recording is still going on).
alter table drives add column finished_at timestamptz;

-- Candidate boards for matching: visible boards within radius_m of any of the given points
-- (the car positions of a segment's tracks), with the attributes of their newest sighting.
-- One call per segment instead of one per track.
create function boards_near_points(
  lons double precision[], lats double precision[], radius_m double precision
) returns table (
  id uuid, lon double precision, lat double precision, status text,
  side text, heading_deg real, box_height real
) language sql stable as $$
  with pts as (
    select st_setsrid(st_makepoint(x, y), 4326)::geography as g
    from unnest(lons, lats) as u(x, y)
  )
  select b.id, st_x(b.location::geometry), st_y(b.location::geometry), b.status,
         s.side, s.heading_deg, s.box_height
  from boards b
  cross join lateral (
    select side, heading_deg, box_height from sightings
    where board_id = b.id order by seen_at desc limit 1
  ) s
  where b.visible
    and exists (select 1 from pts where st_dwithin(b.location, pts.g, radius_m))
$$;
