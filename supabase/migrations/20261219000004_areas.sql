-- Administrative areas for the per-municipality view.
-- Source: OCHA COD-AB Lebanon (Council for Development and Reconstruction), CC BY-IGO,
-- https://data.humdata.org/dataset/cod-ab-lbn. Levels: 1 governorate (8), 2 district / caza (26),
-- 3 cadastral area (1,609). Lebanon publishes no municipality polygons; a municipality is one
-- or more cadastral areas (most often exactly one), so level 3 is the closest public proxy.

create table areas (
  pcode         text primary key,              -- e.g. LBN.002.004.017; parent = drop the last part
  level         int not null check (level between 1 and 3),
  name_en       text not null,
  name_ar       text,
  parent_pcode  text references areas(pcode),
  geom          geometry(multipolygon, 4326) not null
);
create index areas_geom_idx on areas using gist (geom);
create index areas_level_idx on areas (level);

alter table areas enable row level security;
create policy "public read areas" on areas for select using (true);

-- Loader: one call per batch of GeoJSON features (scripts/load_areas.py).
create function load_areas(level int, features jsonb) returns int language sql as $$
  insert into areas (pcode, level, name_en, name_ar, parent_pcode, geom)
  select f->'properties'->>format('adm%s_pcode', level),
         level,
         f->'properties'->>format('adm%s_name', level),
         f->'properties'->>format('adm%s_name1', level),
         case when level > 1 then f->'properties'->>format('adm%s_pcode', level - 1) end,
         st_multi(st_makevalid(st_setsrid(st_geomfromgeojson(f->>'geometry'), 4326)))
  from jsonb_array_elements(features) f
  on conflict (pcode) do update set name_en = excluded.name_en, name_ar = excluded.name_ar, geom = excluded.geom
  returning 1
$$;

-- Each board's cadastral area, filled automatically from its location.
alter table boards add column area_pcode text references areas(pcode);
create index boards_area_idx on boards (area_pcode);

create function set_board_area() returns trigger language plpgsql as $$
begin
  new.area_pcode := (select pcode from areas
                     where level = 3 and st_intersects(geom, new.location::geometry) limit 1);
  return new;
end $$;

create trigger boards_set_area before insert or update of location on boards
for each row execute function set_board_area();

-- Visible boards per area at every level (a board in cadastre LBN.002.004.017 also counts for
-- district LBN.002.004 and governorate LBN.002). Feeds the colours of the zoomed-out map.
create function area_counts() returns table (pcode text, boards bigint) language sql stable as $$
  with c3 as (select area_pcode as p, count(*) n from boards where visible and area_pcode is not null group by 1)
  select p, n from c3
  union all
  select regexp_replace(p, '\.[^.]+$', ''), sum(n)::bigint from c3 group by 1
  union all
  select regexp_replace(p, '\.[^.]+\.[^.]+$', ''), sum(n)::bigint from c3 group by 1
$$;

-- Board list for one area at any level (prefix match on the hierarchical pcode).
create function boards_in_area(p text) returns table (
  id uuid, lon double precision, lat double precision, first_seen timestamptz, last_seen timestamptz,
  sighting_count int, status text, cover_crop_path text, area_pcode text
) language sql stable as $$
  select b.id, st_x(b.location::geometry), st_y(b.location::geometry), b.first_seen, b.last_seen,
         b.sighting_count, b.status, b.cover_crop_path, b.area_pcode
  from boards b
  where b.visible and (b.area_pcode = p or b.area_pcode like p || '.%')
  order by b.last_seen desc
$$;

-- Simplified outlines for the map (exported once to static files by scripts/load_areas.py).
create function areas_geojson(lvl int, tolerance double precision) returns jsonb language sql stable as $$
  select jsonb_build_object('type', 'FeatureCollection', 'features', coalesce(jsonb_agg(jsonb_build_object(
    'type', 'Feature',
    'geometry', st_asgeojson(st_simplifypreservetopology(geom, tolerance), 5)::jsonb,
    'properties', jsonb_build_object('pcode', pcode, 'name_en', name_en, 'name_ar', name_ar,
      'parent', parent_pcode,
      'bbox', jsonb_build_array(round(st_xmin(geom)::numeric, 4), round(st_ymin(geom)::numeric, 4),
                                round(st_xmax(geom)::numeric, 4), round(st_ymax(geom)::numeric, 4)))
  )), '[]'::jsonb))
  from areas where level = lvl
$$;
