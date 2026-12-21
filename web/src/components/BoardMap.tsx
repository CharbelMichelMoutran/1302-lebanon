"use client";

// The public map. Zoomed out it shows areas coloured by how many boards they hold
// (governorates, then districts); zoomed in, municipality (cadastral) outlines and one point per
// physical board, clustered when crowded. Click an area to drill down, search by name, or use
// the breadcrumb in the area panel to go back up.
// MapLibre needs the browser (WebGL, window), so this component is loaded with ssr: false.

import maplibregl, { GeoJSONSource, Map as MlMap, MapMouseEvent } from "maplibre-gl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AreaIndex, LEVEL_ZOOM, loadIndex, search } from "@/lib/areas";
import { Filter, matches } from "@/lib/search";
import { Board, VERDICT_COLOR, supabase } from "@/lib/supabase";
import AreaPanel from "./AreaPanel";
import AreaSearch from "./AreaSearch";
import AskBar, { SearchIcon } from "./AskBar";
import BoardPanel from "./BoardPanel";
import DateFilter from "./DateFilter";

// Positron: OpenFreeMap's minimal light style, made for putting data on top of it
const STYLE = "https://tiles.openfreemap.org/styles/positron";
const LEBANON: [[number, number], [number, number]] = [[35.1, 33.05], [36.65, 34.7]];
const MAX_BOUNDS: [[number, number], [number, number]] = [[34.85, 32.85], [36.95, 34.9]];
// one calm navy-grey family for density; red and blue are reserved for the board verdicts
const DENSITY: maplibregl.ExpressionSpecification = [
  "step", ["coalesce", ["get", "boards"], 0], "rgba(255,255,255,0)", 1, "#e4e9ef", 5, "#c3ccd8", 20, "#8796ab", 100, "#3d4f68",
];
const LEVELS = [1, 2, 3] as const;
// zoom band in which each level's areas are the clickable, coloured layer
const BAND: Record<1 | 2 | 3, [number, number]> = { 1: [0, LEVEL_ZOOM[2]], 2: [LEVEL_ZOOM[2], LEVEL_ZOOM[3]], 3: [LEVEL_ZOOM[3], 24] };
const POINTS_MINZOOM = LEVEL_ZOOM[3] - 0.6;
const EMPTY: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };

function boardsGeoJSON(boards: Board[]): GeoJSON.FeatureCollection {
  return {
    type: "FeatureCollection",
    features: boards.map((b) => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: [b.lon, b.lat] },
      properties: { id: b.id, status: b.status, verdict: b.verdict },
    })),
  };
}

const countLabel: maplibregl.ExpressionSpecification = [
  "concat", ["get", "name_en"],
  ["case", [">", ["coalesce", ["get", "boards"], 0], 0], ["concat", "\n", ["to-string", ["get", "boards"]], " boards"], ""],
];

export default function BoardMap() {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MlMap | null>(null);
  const areaData = useRef<Partial<Record<1 | 2 | 3, GeoJSON.FeatureCollection>>>({});
  const counts = useRef<Map<string, number>>(new Map());
  const [index, setIndex] = useState<Map<string, AreaIndex> | null>(null);
  const [boards, setBoards] = useState<Board[]>([]);
  const [zoom, setZoom] = useState(0);
  const [selectedBoard, setSelectedBoard] = useState<Board | null>(null);
  const [selectedArea, setSelectedArea] = useState<AreaIndex | null>(null);
  // last-seen date range filter on the points ("" = no bound), applied in SQL
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const filter = useRef({ from, to });
  filter.current = { from, to };
  const boardsRef = useRef<Board[]>([]);
  boardsRef.current = boards;
  // AI search filter (structure, mount, content, verdict, articles...), applied to the loaded boards
  const [ask, setAsk] = useState<Filter | null>(null);
  const [askOpen, setAskOpen] = useState(false);
  const askRef = useRef(ask);
  askRef.current = ask;
  const shown = useMemo(() => (ask ? boards.filter((b) => matches(b, ask)) : boards), [boards, ask]);
  const indexRef = useRef(index);
  indexRef.current = index;

  // Visible boards inside the current view (PostGIS bounding-box query), for the points layer.
  const loadBoards = useCallback(async () => {
    const m = map.current;
    if (!m) return;
    const b = m.getBounds();
    const { from, to } = filter.current;
    const { data, error } = await supabase.rpc("boards_in_view", {
      min_lon: b.getWest(), min_lat: b.getSouth(), max_lon: b.getEast(), max_lat: b.getNorth(),
      seen_after: from ? new Date(from).toISOString() : null,
      seen_before: to ? new Date(`${to}T23:59:59`).toISOString() : null,
    });
    if (error) return console.error(error);
    setBoards(data as Board[]);
  }, []);

  // Board counts per area are baked into each area's properties, so labels can show them.
  const applyCounts = useCallback(() => {
    for (const lvl of LEVELS) {
      const fc = areaData.current[lvl];
      if (!fc?.features.length) continue;
      for (const f of fc.features) f.properties!.boards = counts.current.get(f.properties!.pcode) ?? 0;
      (map.current?.getSource(`area${lvl}`) as GeoJSONSource | undefined)?.setData(fc);
    }
  }, []);

  const loadCounts = useCallback(async () => {
    const { data, error } = await supabase.rpc("area_counts");
    if (error) return console.error(error);
    counts.current = new Map((data as { pcode: string; boards: number }[]).map((r) => [r.pcode, Number(r.boards)]));
    applyCounts();
  }, [applyCounts]);

  const loading = useRef<Partial<Record<1 | 2 | 3, Promise<void>>>>({});
  const loadLevel = useCallback((lvl: 1 | 2 | 3) => {
    loading.current[lvl] ??= fetch(`/areas/level${lvl}.geojson`)
      .then((r) => r.json())
      .then((fc: GeoJSON.FeatureCollection) => {
        areaData.current[lvl] = fc;
        applyCounts();
      });
    return loading.current[lvl]!;
  }, [applyCounts]);

  const highlight = useCallback((a: AreaIndex | null) => {
    const f = a && areaData.current[a.level]?.features.find((x) => x.properties!.pcode === a.pcode);
    (map.current?.getSource("selected") as GeoJSONSource | undefined)?.setData(f ? { type: "FeatureCollection", features: [f] } : EMPTY);
  }, []);

  const goToArea = useCallback(async (a: AreaIndex | null) => {
    const m = map.current;
    if (!m) return;
    setSelectedBoard(null);
    setSelectedArea(a);
    if (!a) {
      highlight(null);
      return void m.fitBounds(LEBANON, { padding: 20 });
    }
    const [w, s, e, n] = a.bbox;
    m.fitBounds([[w, s], [e, n]], { padding: { top: 70, bottom: 40, left: window.innerWidth > 640 ? 420 : 20, right: 60 }, maxZoom: 15 });
    await loadLevel(a.level);
    highlight(a);
  }, [highlight, loadLevel]);

  const openBoard = useCallback((b: Board) => {
    setSelectedBoard(b);
    const m = map.current;
    m?.easeTo({ center: [b.lon, b.lat], zoom: Math.max(m.getZoom(), 15) });
  }, []);

  useEffect(() => {
    loadIndex().then(setIndex).catch(console.error);
    const m = new maplibregl.Map({
      container: container.current!, style: STYLE, bounds: LEBANON, maxBounds: MAX_BOUNDS, minZoom: 7.3,
      fitBoundsOptions: { padding: 20 },
      attributionControl: { compact: true, customAttribution: "Boundaries © OCHA / CDR (CC BY-IGO)" },
    });
    map.current = m;
    m.once("load", () => container.current?.querySelector(".maplibregl-ctrl-attrib")?.classList.remove("maplibregl-compact-show"));
    m.addControl(new maplibregl.GeolocateControl({}), "bottom-right");
    m.addControl(new maplibregl.ScaleControl({}), "bottom-left");
    m.dragRotate.disable();
    m.touchZoomRotate.disableRotation();

    // Trackpad navigation: two-finger swipe moves the map, pinch zooms. Browsers report a pinch
    // as a wheel event with ctrlKey set, so that's how the two are told apart. The plain scroll
    // wheel no longer zooms (the +/- buttons do), so scrolling past the map never zooms by accident.
    m.scrollZoom.disable();
    const canvas = m.getCanvasContainer();
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      if (e.ctrlKey) {
        const r = canvas.getBoundingClientRect();
        const around = m.unproject([e.clientX - r.left, e.clientY - r.top]);
        m.zoomTo(m.getZoom() - e.deltaY * 0.012, { around, duration: 0 });
      } else {
        m.panBy([e.deltaX, e.deltaY], { duration: 0 });
      }
    };
    canvas.addEventListener("wheel", onWheel, { passive: false });

    m.on("load", () => {
      const firstLabel = m.getStyle().layers.find((l) => l.type === "symbol")?.id; // draw areas under base-map labels

      // Base map recoloured to the site palette: cool grey-blue land, pale blue sea, white roads.
      const restyle: [RegExp, string, string][] = [
        [/^background$/, "background-color", "#edf1f5"],
        [/^water$/, "fill-color", "#d6e1ec"],
        [/^(park|landcover_wood|landuse_residential)$/, "fill-color", "#e6ebf0"],
        [/^building$/, "fill-color", "#e1e6ec"],
        [/^highway_.*_casing$/, "line-color", "#dfe4ea"],
        [/^highway_(minor|path|.*_inner|.*_subtle)$/, "line-color", "#ffffff"],
        [/^waterway$/, "line-color", "#d6e1ec"],
      ];
      for (const l of m.getStyle().layers) {
        const hit = restyle.find(([re]) => re.test(l.id));
        if (hit) m.setPaintProperty(l.id, hit[1], hit[2]);
      }

      // Mask: the world with Lebanon cut out, on top of the whole base map (labels included), so
      // neighbouring countries and the sea fade to near-white and Lebanon stands out. Our own
      // layers are added above it. A thin navy-grey line marks the border.
      m.addSource("mask", { type: "geojson", data: "/areas/mask.geojson" });
      m.addLayer({ id: "mask", type: "fill", source: "mask", paint: { "fill-color": "#ffffff", "fill-opacity": 0.8 } });
      m.addSource("outline", { type: "geojson", data: "/areas/outline.geojson" });
      m.addLayer({ id: "outline", type: "line", source: "outline", layout: { "line-join": "round" }, paint: { "line-color": "#8796ab", "line-width": 1 } });

      for (const lvl of LEVELS) {
        const [minzoom, maxzoom] = BAND[lvl];
        m.addSource(`area${lvl}`, { type: "geojson", data: EMPTY });
        if (lvl < 3) {
          m.addLayer({
            id: `area${lvl}-fill`, type: "fill", source: `area${lvl}`, minzoom, maxzoom,
            paint: {
              "fill-color": DENSITY,
              "fill-opacity": 0.55,
            },
          }, firstLabel);
        } else {
          // invisible fill: makes the whole cadastre clickable, not just its outline
          m.addLayer({ id: "area3-fill", type: "fill", source: "area3", minzoom, paint: { "fill-color": "#000", "fill-opacity": 0 } }, firstLabel);
        }
        m.addLayer({
          id: `area${lvl}-line`, type: "line", source: `area${lvl}`, minzoom,
          maxzoom: lvl === 1 ? LEVEL_ZOOM[3] : 24,
          // thin white seams between areas, like consumer maps; only the selection is coloured
          paint: { "line-color": "#c9d1db", "line-width": lvl === 1 ? 2.2 : lvl === 2 ? 1.4 : 1 },
        });
        m.addLayer({
          id: `area${lvl}-label`, type: "symbol", source: `area${lvl}`, minzoom: lvl === 3 ? 12 : minzoom, maxzoom,
          layout: { "text-field": countLabel, "text-size": lvl === 1 ? 13 : 12, "text-font": ["Noto Sans Regular"], "text-max-width": 8, "text-line-height": 1.3 },
          paint: { "text-color": "#2b3a4d", "text-halo-color": "rgba(255,255,255,0.9)", "text-halo-width": 1.5 },
        });
      }
      m.addSource("selected", { type: "geojson", data: EMPTY });
      m.addLayer({ id: "selected-line", type: "line", source: "selected", paint: { "line-color": "#0c1a2b", "line-width": 2.5 } });

      m.addSource("boards", { type: "geojson", data: EMPTY, cluster: true, clusterRadius: 40, clusterMaxZoom: 15 });
      m.addLayer({
        id: "clusters", type: "circle", source: "boards", filter: ["has", "point_count"], minzoom: POINTS_MINZOOM,
        paint: {
          "circle-color": "#0c1a2b",
          "circle-radius": ["step", ["get", "point_count"], 13, 10, 16, 50, 21],
        },
      });
      m.addLayer({
        id: "cluster-count", type: "symbol", source: "boards", filter: ["has", "point_count"], minzoom: POINTS_MINZOOM,
        layout: { "text-field": ["get", "point_count_abbreviated"], "text-size": 12, "text-font": ["Noto Sans Bold"] },
        paint: { "text-color": "#fff" },
      });
      m.addLayer({
        id: "points", type: "circle", source: "boards", filter: ["!", ["has", "point_count"]], minzoom: POINTS_MINZOOM,
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 11, 5, 16, 9],
          // fill = Decree 1302 verdict; ring = matching status (amber: possible duplicate)
          "circle-color": ["match", ["get", "verdict"], "violation", VERDICT_COLOR.violation, "clear", VERDICT_COLOR.clear, VERDICT_COLOR.pending],
          "circle-stroke-width": ["case", ["==", ["get", "status"], "possible_duplicate"], 3, 2],
          "circle-stroke-color": ["case", ["==", ["get", "status"], "possible_duplicate"], "#f59e0b", "#fff"],
        },
      });

      const clickable = ["clusters", "points", "area1-fill", "area2-fill", "area3-fill"];
      // One click handler, topmost thing wins: cluster > board > area of the current level.
      m.on("click", async (e: MapMouseEvent) => {
        const f = m.queryRenderedFeatures(e.point, { layers: clickable })[0];
        if (!f) return;
        if (f.layer.id === "clusters") {
          const z = await (m.getSource("boards") as GeoJSONSource).getClusterExpansionZoom(f.properties.cluster_id);
          return m.easeTo({ center: (f.geometry as GeoJSON.Point).coordinates as [number, number], zoom: z });
        }
        if (f.layer.id === "points") {
          const b = boardsRef.current.find((x) => x.id === f.properties.id);
          return b && setSelectedBoard(b);
        }
        const a = indexRef.current?.get(f.properties.pcode);
        if (a) goToArea(a);
      });
      for (const l of clickable) {
        m.on("mouseenter", l, () => (m.getCanvas().style.cursor = "pointer"));
        m.on("mouseleave", l, () => (m.getCanvas().style.cursor = ""));
      }

      const onZoom = () => {
        const z = m.getZoom();
        setZoom(z);
        if (z >= LEVEL_ZOOM[2] - 1) loadLevel(2);
        if (z >= LEVEL_ZOOM[3] - 1) loadLevel(3); // the detailed file is only fetched when needed
      };
      m.on("zoomend", onZoom);
      m.on("moveend", loadBoards);
      loadLevel(1).then(loadCounts);
      onZoom();
      loadBoards();
    });

    // Live updates: the worker inserts boards while a drive is processed; points and counts refresh.
    const channel = supabase
      .channel("boards")
      .on("postgres_changes", { event: "*", schema: "public", table: "boards" }, () => (loadBoards(), loadCounts()))
      // flags are written just after the sighting: refresh colours when they land
      .on("postgres_changes", { event: "*", schema: "public", table: "flags" }, () => loadBoards())
      .subscribe();

    return () => {
      supabase.removeChannel(channel);
      canvas.removeEventListener("wheel", onWheel);
      m.remove();
    };
  }, [loadBoards, loadCounts, loadLevel, goToArea]);

  useEffect(() => {
    loadBoards();
  }, [from, to, loadBoards]);

  // points layer = loaded boards that pass the AI filter
  useEffect(() => {
    (map.current?.getSource("boards") as GeoJSONSource | undefined)?.setData(boardsGeoJSON(shown));
  }, [shown]);

  // a place named in the search ("...in Jounieh") opens that area
  const applyAsk = useCallback((f: Filter | null) => {
    setAsk(f);
    const hit = f?.area && indexRef.current ? search(indexRef.current, f.area)[0] : undefined;
    if (hit) goToArea(hit);
  }, [goToArea]);

  return (
    <div className="absolute inset-0">
      {/* inline size: maplibre-gl.css sets position: relative on the container, and plain CSS
          beats Tailwind's layered classes, so a className here would collapse it to 0 px */}
      <div ref={container} style={{ position: "absolute", inset: 0 }} />

      {/* one slim bar: "Search the map" (opens the plain-words search), place search, last-seen range.
          It stays clear of the area panel (left) and, on wide screens, the board panel (right). */}
      <div className={`absolute right-16 top-3 ${selectedArea ? "left-3 sm:left-[408px]" : "left-3"} ${selectedBoard ? "xl:right-[460px]" : ""}`}>
        <div className="card max-w-[44rem]">
          {askOpen ? (
            <AskBar onFilter={applyAsk} onClose={() => setAskOpen(false)} />
          ) : (
            <div className="flex items-center divide-x divide-line">
              <button onClick={() => setAskOpen(true)} className="flex h-11 shrink-0 items-center gap-2 px-3.5 font-display text-[1.1rem] hover:bg-wash" aria-label="Search the map">
                <SearchIcon /><span className="hidden sm:inline">Search the map</span>
              </button>
              <div className="min-w-0 flex-1"><AreaSearch index={index} onPick={goToArea} /></div>
              <DateFilter from={from} to={to} onChange={(f, t) => (setFrom(f), setTo(t))} />
            </div>
          )}
        </div>
        {ask && (
          <div className="card mt-1.5 inline-flex max-w-full items-center gap-3 py-1.5 pl-3 pr-1.5 text-sm">
            <span className="truncate"><span className="text-muted">Showing </span>{ask.summary || "filtered boards"}</span>
            {zoom >= POINTS_MINZOOM && <span className="shrink-0 text-xs text-muted tabular-nums">{shown.length} in view</span>}
            <button onClick={() => applyAsk(null)} className="shrink-0 rounded-[3px] px-2 py-0.5 text-muted hover:bg-wash hover:text-ink">Clear</button>
          </div>
        )}
      </div>

      <div className="card absolute right-3 top-3 flex flex-col overflow-hidden">
        <button onClick={() => map.current?.zoomIn()} className="h-11 w-11 text-xl leading-none hover:bg-wash" aria-label="Zoom in" title="Zoom in">+</button>
        <div className="mx-2 h-px bg-line" />
        <button onClick={() => map.current?.zoomOut()} className="h-11 w-11 text-xl leading-none hover:bg-wash" aria-label="Zoom out" title="Zoom out">−</button>
      </div>

      {selectedArea && index && (
        <AreaPanel area={selectedArea} index={index} onPickArea={goToArea} onPickBoard={openBoard} onClose={() => goToArea(null)} />
      )}
      {selectedBoard && <BoardPanel board={selectedBoard} onClose={() => setSelectedBoard(null)} />}

      {zoom >= POINTS_MINZOOM && !selectedArea && !selectedBoard && (
        <div className="card absolute bottom-10 left-3 space-y-1 px-3 py-2 text-xs">
          {([["violation", "Possible violation"], ["clear", "Nothing found"], ["pending", "Not classified yet"]] as const).map(([v, t]) => (
            <div key={v} className="flex items-center gap-2">
              <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: VERDICT_COLOR[v] }} />{t}
            </div>
          ))}
        </div>
      )}

      <p className="pointer-events-none absolute bottom-8 left-1/2 hidden -translate-x-1/2 whitespace-nowrap rounded-[3px] bg-white/85 px-3 py-1 text-xs text-muted lg:block">
        Two-finger swipe to move · pinch or +/− to zoom · click an area to open it
      </p>
    </div>
  );
}
