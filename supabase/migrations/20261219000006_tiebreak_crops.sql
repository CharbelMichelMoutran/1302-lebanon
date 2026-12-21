-- Matching candidates also return their newest crop + box, so close calls can be shown to the
-- vision model ("is this the same physical structure?") next to the new crop.
drop function boards_near_points(double precision[], double precision[], double precision);
create function boards_near_points(
  lons double precision[], lats double precision[], radius_m double precision
) returns table (
  id uuid, lon double precision, lat double precision, status text,
  side text, heading_deg real, box_height real, crop_path text, crop_box real[]
) language sql stable as $$
  with pts as (
    select st_setsrid(st_makepoint(x, y), 4326)::geography as g
    from unnest(lons, lats) as u(x, y)
  )
  select b.id, st_x(b.location::geometry), st_y(b.location::geometry), b.status,
         s.side, s.heading_deg, s.box_height, s.crop_path, s.crop_box
  from boards b
  cross join lateral (
    select side, heading_deg, box_height, crop_path, crop_box from sightings
    where board_id = b.id order by seen_at desc limit 1
  ) s
  where b.visible
    and exists (select 1 from pts where st_dwithin(b.location, pts.g, radius_m))
$$;
