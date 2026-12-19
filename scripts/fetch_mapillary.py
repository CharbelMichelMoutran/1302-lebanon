"""Download a small, diverse sample of Mapillary street-level images for the feasibility test.

For each area (a lon/lat bounding box) we list images, group them by sequence (one drive),
prefer the most recent sequences, and take evenly spaced images so the sample isn't
30 near-identical frames of the same block. Images are CC BY-SA 4.0 (see docs/data-sources.md).

--set test  (default): the 4 areas of the hand-labeled test set -> data/mapillary
--set train: other Lebanese areas for training data -> data/mapillary_train. Sequences
that appear in the test set are excluded, so no drive leaks from training into the test.

Usage: python scripts/fetch_mapillary.py [--per-area 15] [--set train]
"""

import argparse
import json
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

API = "https://graph.mapillary.com/images"
FIELDS = "id,captured_at,compass_angle,computed_geometry,sequence,thumb_2048_url"

# Busy, display-dense streets. bbox = min_lon, min_lat, max_lon, max_lat
AREAS = {
    "hamra": "35.477,33.893,35.487,33.900",
    "dora": "35.540,33.885,35.560,33.900",
    "jal_el_dib": "35.575,33.900,35.595,33.920",
    "jounieh": "35.610,33.960,35.640,33.990",
}

# Training areas: spread over the country, none overlapping the test boxes above.
TRAIN_AREAS = {
    "tripoli": "35.830,34.425,35.850,34.445",
    "batroun": "35.650,34.245,35.665,34.260",
    "byblos": "35.640,34.115,35.660,34.130",
    "dbayeh": "35.595,33.925,35.615,33.955",
    "achrafieh": "35.515,33.885,35.530,33.895",
    "hazmieh": "35.530,33.850,35.550,33.865",
    "saida": "35.365,33.552,35.385,33.570",
    "nabatieh": "35.460,33.360,35.500,33.390",
    "zahle": "35.880,33.830,35.930,33.870",
    "chtaura": "35.820,33.800,35.890,33.840",
}

OUT = Path("data/mapillary")


def load_token() -> str:
    for line in Path(".env").read_text().splitlines():
        if line.startswith("MAPILLARY_TOKEN="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("MAPILLARY_TOKEN missing from .env")


def get_json(url: str, token: str) -> dict:
    # Token goes in a header, not the URL, so it never lands in logs or saved metadata.
    req = urllib.request.Request(url, headers={"Authorization": f"OAuth {token}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def fetch(url: str, path: Path, tries: int = 4) -> bool:
    """Download with retries: one network timeout shouldn't kill a 500-image run."""
    for attempt in range(tries):
        try:
            urllib.request.urlretrieve(url, path)
            return True
        except OSError:
            path.unlink(missing_ok=True)
            time.sleep(5 * (attempt + 1))
    return False


def list_images(bbox: str, token: str) -> list[dict]:
    q = urllib.parse.urlencode({"bbox": bbox, "fields": FIELDS, "limit": 2000})
    return get_json(f"{API}?{q}", token).get("data", [])


def sample(images: list[dict], n: int) -> list[dict]:
    """Spread n picks across the newest sequences, evenly spaced within each one."""
    by_seq = defaultdict(list)
    for img in images:
        if img.get("thumb_2048_url"):
            by_seq[img["sequence"]].append(img)
    seqs = sorted(by_seq.values(), key=lambda s: max(i["captured_at"] for i in s), reverse=True)
    picks, per_seq = [], max(1, n // max(1, min(len(seqs), 5)))
    for seq in seqs:
        seq.sort(key=lambda i: i["captured_at"])
        step = max(1, len(seq) // per_seq)
        picks.extend(seq[::step][:per_seq])
        if len(picks) >= n:
            break
    return picks[:n]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-area", type=int, default=15)
    ap.add_argument("--set", choices=["test", "train"], default="test")
    ap.add_argument("--areas", nargs="*", help="only these areas (retry the ones that failed)")
    args = ap.parse_args()
    token = load_token()

    areas, out_root, exclude = AREAS, OUT, set()
    if args.set == "train":
        areas, out_root = TRAIN_AREAS, Path("data/mapillary_train")
        exclude = {m["sequence"] for f in OUT.glob("*/metadata.json") for m in json.loads(f.read_text())}

    if args.areas:
        areas = {a: areas[a] for a in args.areas}
    for area, bbox in areas.items():
        try:
            listed = list_images(bbox, token)
        except OSError as e:
            print(f"{area}: listing failed ({e}), skipped")
            continue
        images = [i for i in listed if i.get("sequence") not in exclude]
        picks = sample(images, args.per_area)
        out_dir = out_root / area
        out_dir.mkdir(parents=True, exist_ok=True)
        meta = []
        for img in picks:
            path = out_dir / f"{img['id']}.jpg"
            if not path.exists():
                if not fetch(img["thumb_2048_url"], path):
                    continue
                time.sleep(0.5)  # be polite to the API
            lon, lat = img["computed_geometry"]["coordinates"]
            meta.append({
                "id": img["id"],
                "file": path.name,
                "lat": lat,
                "lon": lon,
                "compass_angle": img.get("compass_angle"),
                "sequence": img["sequence"],
                "captured_at": datetime.fromtimestamp(img["captured_at"] / 1000, timezone.utc).isoformat(),
                "source": f"https://www.mapillary.com/app/?pKey={img['id']}",
                "license": "CC BY-SA 4.0",
            })
        (out_dir / "metadata.json").write_text(json.dumps(meta, indent=2))
        years = sorted({m["captured_at"][:4] for m in meta})
        print(f"{area}: {len(images)} available, saved {len(meta)}, years {years}")


if __name__ == "__main__":
    main()
