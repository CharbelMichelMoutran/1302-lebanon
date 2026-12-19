// Administrative areas: 1 governorate, 2 district (caza), 3 cadastral area.
// Source: OCHA COD-AB Lebanon (CDR), CC BY-IGO. Lebanon publishes no municipality polygons;
// a municipality is one or more cadastral areas, so level 3 stands in for "municipality".

export type AreaIndex = { pcode: string; level: 1 | 2 | 3; name_en: string; name_ar: string | null; bbox: [number, number, number, number] };

export const LEVEL_NAME = { 1: "Governorate", 2: "District", 3: "Municipality / cadastral area" } as const;

/** Zoom bands: which level the map shows. Below 8.6 governorates, then districts, then cadastres. */
export const LEVEL_ZOOM = { 2: 8.6, 3: 10.6 } as const;

export const parentOf = (pcode: string) => pcode.split(".").slice(0, -1).join(".");
export const levelOf = (pcode: string) => (pcode.split(".").length - 1) as 1 | 2 | 3;

/** pcode -> ancestors from governorate down to itself, e.g. [gov, district, cadastre] */
export function lineage(pcode: string): string[] {
  const parts = pcode.split(".");
  return parts.slice(2).map((_, i) => parts.slice(0, i + 2).join("."));
}

let indexPromise: Promise<Map<string, AreaIndex>> | null = null;
export function loadIndex() {
  indexPromise ??= fetch("/areas/index.json")
    .then((r) => r.json())
    .then((rows: AreaIndex[]) => new Map(rows.map((a) => [a.pcode, a])));
  return indexPromise;
}

/** Search names in English or Arabic; ignores case, accents, hyphens and "el-"/"al-" variants. */
const norm = (s: string) =>
  s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/\b(el|al|ech|ed|es|ez|er|en)[- ]/g, "").replace(/[-'’ ]/g, "");

export function search(index: Map<string, AreaIndex>, q: string, limit = 8): AreaIndex[] {
  const n = norm(q);
  if (n.length < 2) return [];
  const hits: [number, AreaIndex][] = [];
  for (const a of index.values()) {
    const en = norm(a.name_en);
    const ar = a.name_ar ?? "";
    const score = en.startsWith(n) || ar.startsWith(q) ? 0 : en.includes(n) || ar.includes(q) ? 1 : -1;
    if (score >= 0) hits.push([score * 10 + a.level, a]); // prefix matches first, then bigger areas
  }
  return hits.sort((x, y) => x[0] - y[0]).slice(0, limit).map((h) => h[1]);
}
