-- Fallback position: when triangulation fails, the worker stores the car position shifted a few
-- metres toward the board's side (sightings.loc_method = 'side_offset'). The map position is the
-- average of the triangulated sightings; if there are none, the newest side-offset estimate; if
-- none of those either (heading unknown), the newest car position.

alter table sightings add column loc_method text check (loc_method in ('triangulated', 'side_offset'));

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
    location        = coalesce(s.tri, s.newest_offset, s.newest_car)
  from (
    select min(seen_at) as first_seen, max(seen_at) as last_seen, count(*) as n,
           (array_agg(crop_path order by seen_at desc))[1] as newest_crop,
           (array_agg(attributes order by seen_at desc) filter (where attributes is not null))[1] as newest_attributes,
           (array_agg(location order by seen_at desc))[1] as newest_car,
           (array_agg(board_location order by seen_at desc) filter (where loc_method = 'side_offset'))[1] as newest_offset,
           st_setsrid(st_makepoint(avg(st_x(board_location::geometry)) filter (where loc_method = 'triangulated'),
                                   avg(st_y(board_location::geometry)) filter (where loc_method = 'triangulated')), 4326)::geography as tri
    from sightings where board_id = b
  ) s
  where id = b;
end $$;
