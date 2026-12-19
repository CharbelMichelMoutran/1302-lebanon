"""Build the map mask: the whole world minus Lebanon, drawn on top of the base map so only
Lebanon shows (no neighbouring countries, sea labels or foreign towns).

Input: Lebanon's outline from OCHA COD-AB (data/boundaries/raw/lbn_admin0.geojson, CC BY-IGO).
Output: web/public/areas/mask.geojson (a world rectangle with Lebanon cut out as a hole) and
web/public/areas/outline.geojson (the border line) and web/public/areas/lebanon.geojson (the
country itself, tinted so it stands out from the faded surroundings). The outline is simplified with
Douglas-Peucker (~30 m tolerance): 13,894 points are far more than a screen can show.

Usage: python3 scripts/make_mask.py
"""

import json
from pathlib import Path

SRC = Path("data/boundaries/raw/lbn_admin0.geojson")
OUT = Path("web/public/areas")
TOL = 0.0003  # degrees, ~30 m


def simplify(pts, tol):
    """Douglas-Peucker: keep the point farthest from the start-end line if it is over tol away,
    recurse on both halves; drop everything else."""
    if len(pts) < 3:
        return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    dx, dy = x2 - x1, y2 - y1
    norm = (dx * dx + dy * dy) ** 0.5 or 1e-12
    best, idx = 0.0, 0
    for i in range(1, len(pts) - 1):
        d = abs(dy * pts[i][0] - dx * pts[i][1] + x2 * y1 - y2 * x1) / norm
        if d > best:
            best, idx = d, i
    if best <= tol:
        return [pts[0], pts[-1]]
    return simplify(pts[: idx + 1], tol)[:-1] + simplify(pts[idx:], tol)


def main():
    import sys
    sys.setrecursionlimit(100000)
    geom = json.loads(SRC.read_text())["features"][0]["geometry"]
    rings = []
    for poly in geom["coordinates"]:
        ring = poly[0]
        # a closed ring starts and ends at the same point, which gives Douglas-Peucker a
        # zero-length baseline: split it in two halves and simplify each
        mid = len(ring) // 2
        pts = simplify(ring[: mid + 1], TOL)[:-1] + simplify(ring[mid:], TOL)
        rings.append([[round(x, 5), round(y, 5)] for x, y in pts])
    for r in rings:
        if r[0] != r[-1]:
            r.append(r[0])
    world = [[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]]
    mask = {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [world] + rings}}
    outline = {"type": "Feature", "properties": {}, "geometry": {"type": "MultiLineString", "coordinates": rings}}
    land = {"type": "Feature", "properties": {}, "geometry": {"type": "MultiPolygon", "coordinates": [[r] for r in rings]}}
    (OUT / "lebanon.geojson").write_text(json.dumps(land, separators=(",", ":")))
    (OUT / "mask.geojson").write_text(json.dumps(mask, separators=(",", ":")))
    (OUT / "outline.geojson").write_text(json.dumps(outline, separators=(",", ":")))
    print(f"{sum(len(r) for r in rings)} points (from {sum(len(p[0]) for p in geom['coordinates'])})")


if __name__ == "__main__":
    main()
