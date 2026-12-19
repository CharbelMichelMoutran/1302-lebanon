"use client";

// The public map. Zoomed out it shows areas coloured by how many boards they hold
// (governorates, then districts); zoomed in, municipality (cadastral) outlines and one point per
// physical board, clustered when crowded. Click an area to drill down, search by name, or use
// the breadcrumb in the area panel to go back up.
// MapLibre needs the browser (WebGL, window), so this component is loaded with ssr: false.

import maplibregl, { GeoJSONSource, Map as MlMap, MapMouseEvent } from "maplibre-gl";
import { useCallback, useEffect, useRef, useState } from "react";
import { AreaIndex, LEVEL_ZOOM, loadIndex } from "@/lib/areas";
import { Board, supabase } from "@/lib/supabase";
import AreaPanel from "./AreaPanel";
import AreaSearch from "./AreaSearch";
import BoardPanel from "./BoardPanel";

// Positron: OpenFreeMap's minimal light style, made for putting data on top of it
const STYLE = "https://tiles.openfreemap.org/styles/positron";
const LEBANON: [[number, number], [number, number]] = [[35.1, 33.05], [36.65, 34.7]];
const MAX_BOUNDS: [[number, number], [number, number]] = [[34.85, 32.85], [36.95, 34.9]];
// one calm colour family for density; red is reserved for the board points ("look here")
const DENSITY: maplibregl.ExpressionSpecification = [
  "step", ["coalesce", ["get", "boards"], 0], "rgba(255,255,255,0)", 1, "#e0e7ff", 5, "#a5b4fc", 20, "#6366f1", 100, "#3730a3",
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
      properties: { id: b.id, status: b.status },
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
  // last-seen date range filter on the points ("" = no bound). TODO: AI filters (structure type, content, flags)
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const filter = useRef({ from, to });
  filter.current = { from, to };
  const boardsRef = useRef<Board[]>([]);
  boardsRef.current = boards;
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
    (m.getSource("boards") as GeoJSONSource | undefined)?.setData(boardsGeoJSON(data as Board[]));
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
    });
    map.current = m;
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

      // Mask: the world with Lebanon cut out, on top of the whole base map (labels included), so
      // neighbouring countries and the sea disappear. Our own layers are added above it.
      // Faded rather than opaque, so neighbours read as faint context; a blurred line under the
      // border acts as a drop shadow that lifts the country off the page.
      // Lebanon gets a warm tint (under the base-map labels); the outside a cool, dull grey.
      m.addSource("lebanon", { type: "geojson", data: "/areas/lebanon.geojson" });
      m.addLayer({ id: "lebanon-tint", type: "fill", source: "lebanon", paint: { "fill-color": "#fde9c8", "fill-opacity": 0.45 } }, firstLabel);
      m.addSource("mask", { type: "geojson", data: "/areas/mask.geojson" });
      m.addLayer({ id: "mask", type: "fill", source: "mask", paint: { "fill-color": "#eef2f6", "fill-opacity": 0.92 } });
      m.addSource("outline", { type: "geojson", data: "/areas/outline.geojson" });
      m.addLayer({ id: "outline-shadow", type: "line", source: "outline", paint: { "line-color": "#0f172a", "line-opacity": 0.2, "line-width": 18, "line-blur": 14 } });
      m.addLayer({ id: "outline", type: "line", source: "outline", paint: { "line-color": "#334155", "line-width": 1.5 } });

      for (const lvl of LEVELS) {
        const [minzoom, maxzoom] = BAND[lvl];
        m.addSource(`area${lvl}`, { type: "geojson", data: EMPTY });
        if (lvl < 3) {
          m.addLayer({
            id: `area${lvl}-fill`, type: "fill", source: `area${lvl}`, minzoom, maxzoom,
            paint: {
              "fill-color": DENSITY,
              "fill-opacity": 0.65,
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
          paint: { "line-color": "#ffffff", "line-width": lvl === 1 ? 2.2 : lvl === 2 ? 1.4 : 1 },
        });
        m.addLayer({
          id: `area${lvl}-label`, type: "symbol", source: `area${lvl}`, minzoom: lvl === 3 ? 12 : minzoom, maxzoom,
          layout: { "text-field": countLabel, "text-size": lvl === 1 ? 13 : 12, "text-font": ["Noto Sans Regular"], "text-max-width": 8, "text-line-height": 1.3 },
          paint: { "text-color": "#334155", "text-halo-color": "rgba(255,255,255,0.9)", "text-halo-width": 1.5 },
        });
      }
      m.addSource("selected", { type: "geojson", data: EMPTY });
      m.addLayer({ id: "selected-line", type: "line", source: "selected", paint: { "line-color": "#4f46e5", "line-width": 2.5 } });

      m.addSource("boards", { type: "geojson", data: EMPTY, cluster: true, clusterRadius: 40, clusterMaxZoom: 15 });
      m.addLayer({
        id: "clusters", type: "circle", source: "boards", filter: ["has", "point_count"], minzoom: POINTS_MINZOOM,
        paint: {
          "circle-color": "#1e293b", "circle-opacity": 0.9,
          "circle-radius": ["step", ["get", "point_count"], 14, 10, 18, 50, 24],
          "circle-stroke-width": 2, "circle-stroke-color": "#fff",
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
          "circle-color": ["match", ["get", "status"], "possibly_removed", "#9ca3af", "possible_duplicate", "#f59e0b", "#dc2626"],
          "circle-stroke-width": 2, "circle-stroke-color": "#fff",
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

  return (
    <div className="absolute inset-0">
      {/* inline size: maplibre-gl.css sets position: relative on the container, and plain CSS
          beats Tailwind's layered classes, so a className here would collapse it to 0 px */}
      <div ref={container} style={{ position: "absolute", inset: 0 }} />

      {/* one floating card for search + filter; same radius, shadow and ring as every other control */}
      <div className={`absolute right-16 top-3 ${selectedArea ? "left-3 sm:left-[408px]" : "left-3"}`}>
        <div className="flex max-w-2xl flex-col divide-y divide-neutral-100 rounded-xl bg-white shadow-md ring-1 ring-black/5 sm:flex-row sm:items-center sm:divide-x sm:divide-y-0">
          <AreaSearch index={index} onPick={goToArea} />
          <div className="flex flex-wrap items-center gap-1.5 px-3 py-2 text-sm text-neutral-600">
            <span className="text-neutral-500">Last seen</span>
            <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} className="rounded-md bg-neutral-50 px-1.5 py-0.5 text-neutral-800" aria-label="Last seen from" />
            <span className="text-neutral-400">–</span>
            <input type="date" value={to} onChange={(e) => setTo(e.target.value)} className="rounded-md bg-neutral-50 px-1.5 py-0.5 text-neutral-800" aria-label="Last seen to" />
            {zoom >= POINTS_MINZOOM && <span className="ml-1 text-xs text-neutral-400">{boards.length} in view</span>}
          </div>
        </div>
      </div>

      <div className="absolute right-3 top-3 flex flex-col overflow-hidden rounded-xl bg-white shadow-md ring-1 ring-black/5">
        <button onClick={() => map.current?.zoomIn()} className="h-11 w-11 text-xl leading-none text-neutral-700 hover:bg-neutral-50" aria-label="Zoom in" title="Zoom in">+</button>
        <div className="mx-2 h-px bg-neutral-100" />
        <button onClick={() => map.current?.zoomOut()} className="h-11 w-11 text-xl leading-none text-neutral-700 hover:bg-neutral-50" aria-label="Zoom out" title="Zoom out">−</button>
      </div>

      {selectedArea && index && (
        <AreaPanel area={selectedArea} index={index} onPickArea={goToArea} onPickBoard={openBoard} onClose={() => goToArea(null)} />
      )}
      {selectedBoard && <BoardPanel board={selectedBoard} onClose={() => setSelectedBoard(null)} />}

      <p className="pointer-events-none absolute bottom-8 left-1/2 hidden -translate-x-1/2 rounded-full bg-white/80 px-3 py-1 text-xs text-neutral-500 lg:block">
        Two-finger swipe to move, pinch or +/− to zoom, click an area to open it. Boundaries: OCHA / CDR (CC BY-IGO); municipalities shown as cadastral areas.
      </p>
    </div>
  );
}
