"use client";

// The public map: one point per physical board, clustered when zoomed out.
// MapLibre needs the browser (WebGL, window), so this component is loaded with ssr: false.

import maplibregl, { GeoJSONSource, Map as MlMap } from "maplibre-gl";
import { useCallback, useEffect, useRef, useState } from "react";
import { Board, supabase } from "@/lib/supabase";
import BoardPanel from "./BoardPanel";

const STYLE = "https://tiles.openfreemap.org/styles/liberty";
const LEBANON: [number, number] = [35.65, 33.9];

function toGeoJSON(boards: Board[]): GeoJSON.FeatureCollection {
  return {
    type: "FeatureCollection",
    features: boards.map((b) => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: [b.lon, b.lat] },
      properties: { id: b.id, status: b.status },
    })),
  };
}

export default function BoardMap() {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MlMap | null>(null);
  const [boards, setBoards] = useState<Board[]>([]);
  const [selected, setSelected] = useState<Board | null>(null);
  const boardsRef = useRef<Board[]>([]);
  boardsRef.current = boards;
  // last-seen date range filter ("" = no bound). TODO: AI filters (structure type, content, flags)
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const filter = useRef({ from, to });
  filter.current = { from, to };

  // Ask Postgres (PostGIS) for the visible boards inside the current view.
  const load = useCallback(async () => {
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
    (m.getSource("boards") as GeoJSONSource | undefined)?.setData(toGeoJSON(data as Board[]));
  }, []);

  useEffect(() => {
    const m = new maplibregl.Map({ container: container.current!, style: STYLE, center: LEBANON, zoom: 8.5 });
    map.current = m;
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    m.addControl(new maplibregl.GeolocateControl({}), "top-right");

    m.on("load", () => {
      m.addSource("boards", { type: "geojson", data: toGeoJSON([]), cluster: true, clusterRadius: 40, clusterMaxZoom: 15 });
      m.addLayer({
        id: "clusters", type: "circle", source: "boards", filter: ["has", "point_count"],
        paint: {
          "circle-color": "#1d4ed8", "circle-opacity": 0.85,
          "circle-radius": ["step", ["get", "point_count"], 14, 10, 18, 50, 24],
          "circle-stroke-width": 2, "circle-stroke-color": "#fff",
        },
      });
      m.addLayer({
        id: "cluster-count", type: "symbol", source: "boards", filter: ["has", "point_count"],
        layout: { "text-field": ["get", "point_count_abbreviated"], "text-size": 12, "text-font": ["Noto Sans Bold"] },
        paint: { "text-color": "#fff" },
      });
      m.addLayer({
        id: "points", type: "circle", source: "boards", filter: ["!", ["has", "point_count"]],
        paint: {
          "circle-radius": 7,
          "circle-color": ["match", ["get", "status"], "possibly_removed", "#9ca3af", "possible_duplicate", "#f59e0b", "#dc2626"],
          "circle-stroke-width": 2, "circle-stroke-color": "#fff",
        },
      });

      m.on("click", "clusters", async (e) => {
        const f = e.features![0];
        const zoom = await (m.getSource("boards") as GeoJSONSource).getClusterExpansionZoom(f.properties.cluster_id);
        m.easeTo({ center: (f.geometry as GeoJSON.Point).coordinates as [number, number], zoom });
      });
      m.on("click", "points", (e) => {
        const id = e.features![0].properties.id;
        setSelected((prev) => boardsRef.current.find((b) => b.id === id) ?? prev);
      });
      for (const l of ["clusters", "points"]) {
        m.on("mouseenter", l, () => (m.getCanvas().style.cursor = "pointer"));
        m.on("mouseleave", l, () => (m.getCanvas().style.cursor = ""));
      }
      m.on("moveend", load);
      load();
    });

    // Live updates: the worker inserts boards while a drive is processed; new points appear.
    const channel = supabase
      .channel("boards")
      .on("postgres_changes", { event: "*", schema: "public", table: "boards" }, () => load())
      .subscribe();

    return () => {
      supabase.removeChannel(channel);
      m.remove();
    };
  }, [load]);

  useEffect(() => {
    load();
  }, [from, to, load]);

  return (
    <div className="absolute inset-0">
      {/* inline size: maplibre-gl.css sets position: relative on the container, and plain CSS
          beats Tailwind's layered classes, so a className here would collapse it to 0 px */}
      <div ref={container} style={{ position: "absolute", inset: 0 }} />
      <div className="absolute left-3 top-3 flex flex-wrap items-center gap-2 rounded-lg bg-white/95 px-3 py-2 text-sm shadow">
        <span className="font-medium">Last seen</span>
        <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} className="rounded border px-1" aria-label="Last seen from" />
        <span>to</span>
        <input type="date" value={to} onChange={(e) => setTo(e.target.value)} className="rounded border px-1" aria-label="Last seen to" />
        <span className="text-neutral-500">{boards.length} boards in view</span>
      </div>
      {selected && <BoardPanel board={selected} onClose={() => setSelected(null)} />}
    </div>
  );
}
