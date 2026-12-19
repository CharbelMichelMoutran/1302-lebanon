"use client";

import dynamic from "next/dynamic";

// MapLibre touches window/WebGL on import, so skip server-side rendering for the map.
const BoardMap = dynamic(() => import("./BoardMap"), { ssr: false });

export default function MapLoader() {
  return <BoardMap />;
}
