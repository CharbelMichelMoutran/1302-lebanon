-- Stage 2: Astra's description of each sighting, and Decree 1302 flags per board.
-- The model's answers live on the sighting (each pass may show a new ad); the board shows the
-- answers of its newest classified sighting. Flags are written by worker/pipeline/rules.py.

alter table sightings
  add column attributes jsonb,   -- {structure, mounted_on, content, ..., reason}; null = not classified
  add column classified_by text, -- model id, e.g. gpt-6.3-astra
  add column crop_box real[];    -- detection box inside the crop, as fractions [x1, y1, x2, y2]

alter table boards add column attributes jsonb;

alter table flags add constraint flags_board_article unique (board_id, article);
create policy "public read flags" on flags for select
  using (exists (select 1 from boards b where b.id = board_id and b.visible));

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
    attributes      = s.newest_attributes
  from (
    select min(seen_at) as first_seen, max(seen_at) as last_seen, count(*) as n,
           (array_agg(crop_path order by seen_at desc))[1] as newest_crop,
           (array_agg(attributes order by seen_at desc) filter (where attributes is not null))[1] as newest_attributes
    from sightings where board_id = b
  ) s
  where id = b;
end $$;

-- Map colour: red = an open flag, grey = not classified yet, blue = no violation found in the
-- articles we can check (never "legal": permits, sizes etc. are not checkable).
create function board_verdict(b boards) returns text language sql stable as $$
  select case
    when exists (select 1 from flags f where f.board_id = b.id and f.status <> 'dismissed') then 'violation'
    when b.attributes is null then 'pending'
    else 'clear'
  end
$$;

drop function boards_in_view(double precision, double precision, double precision, double precision, timestamptz, timestamptz);
create function boards_in_view(
  min_lon double precision, min_lat double precision,
  max_lon double precision, max_lat double precision,
  seen_after timestamptz default null, seen_before timestamptz default null
) returns table (
  id uuid, lon double precision, lat double precision,
  first_seen timestamptz, last_seen timestamptz, sighting_count int,
  status text, cover_crop_path text, attributes jsonb, verdict text, articles text[]
) language sql stable as $$
  select b.id, st_x(b.location::geometry), st_y(b.location::geometry),
         b.first_seen, b.last_seen, b.sighting_count, b.status, b.cover_crop_path,
         b.attributes, board_verdict(b),
         array(select f.article from flags f where f.board_id = b.id and f.status <> 'dismissed' order by f.article)
  from boards b
  where b.visible
    and b.location::geometry && st_makeenvelope(min_lon, min_lat, max_lon, max_lat, 4326)
    and (seen_after is null or b.last_seen >= seen_after)
    and (seen_before is null or b.last_seen <= seen_before)
$$;

drop function boards_in_area(text);
create function boards_in_area(p text) returns table (
  id uuid, lon double precision, lat double precision, first_seen timestamptz, last_seen timestamptz,
  sighting_count int, status text, cover_crop_path text, area_pcode text,
  attributes jsonb, verdict text, articles text[]
) language sql stable as $$
  select b.id, st_x(b.location::geometry), st_y(b.location::geometry), b.first_seen, b.last_seen,
         b.sighting_count, b.status, b.cover_crop_path, b.area_pcode,
         b.attributes, board_verdict(b),
         array(select f.article from flags f where f.board_id = b.id and f.status <> 'dismissed' order by f.article)
  from boards b
  where b.visible and (b.area_pcode = p or b.area_pcode like p || '.%')
  order by b.last_seen desc
$$;

-- Flags are written just after the sighting that triggered them: the map listens to both.
alter publication supabase_realtime add table flags;
