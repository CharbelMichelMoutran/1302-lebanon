// Segments are saved in the phone's browser storage (IndexedDB) the moment they close, and
// deleted only after the upload succeeds. A crash, a closed tab or no signal never loses a drive:
// opening the recorder again resumes the pending uploads.

export type GpsPoint = { t: number; lat: number; lon: number; acc: number; heading: number | null; speed: number | null };

export type PendingSegment = {
  key: string;           // `${driveId}/${idx}`
  driveId: string;
  idx: number;
  startedAt: string;     // ISO time of the first video frame
  ext: "mp4" | "webm";
  mime: string;
  video: Blob;
  // phone_up: phone edge pointing up while recording (gravity sensor), null if unknown
  gps: { started_at: string; points: GpsPoint[]; phone_up: string | null };
  segmentId?: string;    // set once registered with the server
  videoPath?: string;
  gpsPath?: string;
};

const DB = "recorder";
const STORE = "segments";

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1);
    req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: "key" });
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function tx<T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await open();
  return new Promise((resolve, reject) => {
    const req = fn(db.transaction(STORE, mode).objectStore(STORE));
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export const putSegment = (s: PendingSegment) => tx("readwrite", (st) => st.put(s));
export const deleteSegment = (key: string) => tx("readwrite", (st) => st.delete(key));
export const pendingSegments = async () =>
  ((await tx("readonly", (st) => st.getAll())) as PendingSegment[]).sort((a, b) =>
    a.driveId === b.driveId ? a.idx - b.idx : a.startedAt.localeCompare(b.startedAt),
  );
