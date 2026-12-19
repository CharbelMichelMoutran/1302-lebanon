"use client";

import dynamic from "next/dynamic";

// Camera, GPS, IndexedDB and MediaRecorder exist only in the browser.
const Recorder = dynamic(() => import("./Recorder"), { ssr: false });

export default function RecorderLoader() {
  return <Recorder />;
}
