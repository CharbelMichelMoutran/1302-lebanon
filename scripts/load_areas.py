"""Load Lebanon's administrative areas into Supabase and export simplified outlines for the map.

Source: OCHA COD-AB (CDR), CC BY-IGO, https://data.humdata.org/dataset/cod-ab-lbn
Download lbn_admin_boundaries.geojson.zip and unzip it into data/boundaries/raw first.

1. Loads governorates, districts and cadastral areas (full detail) into the `areas` table,
   in batches through the load_areas() SQL function. PostGIS keeps the exact polygons for
   point-in-polygon (which area is this board in?).
2. Asks PostGIS for simplified outlines and writes them to web/public/areas/ as static files:
   the map only draws them, so ~100x lighter geometry is plenty.
3. Re-assigns existing boards to their area.

Usage: .venv/bin/python scripts/load_areas.py
"""

import json
from pathlib import Path

from worker.pipeline.db import Supabase

RAW = Path("data/boundaries/raw")
OUT = Path("web/public/areas")
# simplification tolerance in degrees (~1e-3 = 100 m): coarse for big areas, finer for cadastres
TOLERANCE = {1: 0.002, 2: 0.001, 3: 0.0003}
BATCH = {1: 1, 2: 5, 3: 40}


def write_index() -> None:
    """Names + bounding boxes of every area (no geometry) for the map's search box."""
    rows = []
    for level in (1, 2, 3):
        for f in json.loads((OUT / f"level{level}.geojson").read_text())["features"]:
            p = f["properties"]
            rows.append({"pcode": p["pcode"], "level": level, "name_en": p["name_en"], "name_ar": p["name_ar"], "bbox": p["bbox"]})
    (OUT / "index.json").write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False))
    print(f"{OUT / 'index.json'}: {len(rows)} areas")


def main() -> None:
    db = Supabase()
    for level in (1, 2, 3):
        feats = json.loads((RAW / f"lbn_admin{level}.geojson").read_text())["features"]
        # resume: skip areas already loaded (the connection may have dropped mid-run)
        have = {r["pcode"] for r in db.select("areas", {"select": "pcode", "level": f"eq.{level}", "limit": "5000"})}
        feats = [f for f in feats if f["properties"][f"adm{level}_pcode"] not in have]
        for i in range(0, len(feats), BATCH[level]):
            db.rpc("load_areas", {"level": level, "features": feats[i:i + BATCH[level]]})
        print(f"level {level}: {len(feats)} new areas loaded ({len(have)} were already there)", flush=True)

    OUT.mkdir(parents=True, exist_ok=True)
    for level in (1, 2, 3):
        fc = db.rpc("areas_geojson", {"lvl": level, "tolerance": TOLERANCE[level]})
        path = OUT / f"level{level}.geojson"
        path.write_text(json.dumps(fc, separators=(",", ":"), ensure_ascii=False))
        print(f"{path}: {len(fc['features'])} features, {path.stat().st_size / 1e6:.2f} MB")

    write_index()

    # touch every board's location so the trigger fills area_pcode
    for b in db.select("boards", {"select": "id,location"}):
        db.update("boards", {"id": b["id"]}, {"location": b["location"]})
    print("boards re-assigned to areas")


if __name__ == "__main__":
    main()
