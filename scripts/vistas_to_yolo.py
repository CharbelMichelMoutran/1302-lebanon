"""Convert Mapillary Vistas v2.0 polygons into a one-class YOLO dataset (roadside_display).

Vistas labels every object in a street photo as a polygon with a class like
"object--sign--advertisement". We keep the display-like classes (DISPLAY_CLASSES),
turn each polygon into its bounding box, and merge them all into class 0, matching
our detector. Backs of signs are dropped, as in docs/labeling-guide.md.

Images are shrunk to --size on the long side while converting: Vistas photos are up to
~4000 px, and decoding them every epoch would make training much slower.
Tiny boxes (under --min-px on the shrunk image) are dropped: too small to learn from.

Images with no display are kept up to --neg-frac of the set: they teach "background".

--big-ads keeps only images containing a medium/large (>= 0.5% of the image) ad, store
sign or banner, and --exclude skips images already used in another converted set: used to
add dashcam-view big boards, the detector's weak spot (see CLAUDE.md).

Usage: .venv/bin/python scripts/vistas_to_yolo.py data/vistas/raw --out data/yolo_vistas --train 5000 --val 500
       .venv/bin/python scripts/vistas_to_yolo.py data/vistas/raw --out data/yolo_vistas_bigads --train 1500 --val 0 \
           --big-ads --exclude data/yolo_vistas/train/images
"""

import argparse
import json
import random
from pathlib import Path

from PIL import Image

# Vistas v2.0 class names that count as a roadside display for us.
DISPLAY_CLASSES = {
    "object--sign--advertisement",
    "object--sign--store",
    "object--sign--information",
    "object--sign--ambiguous",
    "object--sign--other",
    "object--banner",
    "object--traffic-sign--front",
    "object--traffic-sign--direction-front",
    "object--traffic-sign--information-parking",
    "object--traffic-sign--temporary-front",
}

# Classes that count as a big board for --big-ads.
AD_CLASSES = {"object--sign--advertisement", "object--sign--store", "object--banner"}
BIG_SHARE = 0.005


def has_big_ad(polygon_file: Path) -> bool:
    data = json.loads(polygon_file.read_text())
    area = data["width"] * data["height"]
    for obj in data["objects"]:
        if obj["label"] in AD_CLASSES:
            xs = [p[0] for p in obj["polygon"]]
            ys = [p[1] for p in obj["polygon"]]
            if (max(xs) - min(xs)) * (max(ys) - min(ys)) / area >= BIG_SHARE:
                return True
    return False


def boxes_for(polygon_file: Path):
    data = json.loads(polygon_file.read_text())
    boxes = []
    for obj in data["objects"]:
        if obj["label"] not in DISPLAY_CLASSES:
            continue
        xs = [p[0] for p in obj["polygon"]]
        ys = [p[1] for p in obj["polygon"]]
        boxes.append((min(xs), min(ys), max(xs), max(ys)))
    return data["width"], data["height"], boxes


def convert(split_dir: Path, out: Path, n: int, args, rng) -> None:
    polygons = sorted((split_dir / "v2.0" / "polygons").glob("*.json"))
    if args.exclude:
        used = {f.stem for f in Path(args.exclude).glob("*.jpg")}
        polygons = [p for p in polygons if p.stem not in used]
    if args.big_ads:
        polygons = [p for p in polygons if has_big_ad(p)]
    rng.shuffle(polygons)
    (out / "images").mkdir(parents=True, exist_ok=True)
    (out / "labels").mkdir(parents=True, exist_ok=True)
    kept = negatives = n_boxes = 0
    for pf in polygons:
        if kept >= n:
            break
        width, height, boxes = boxes_for(pf)
        scale = min(1.0, args.size / max(width, height))
        boxes = [b for b in boxes if min(b[2] - b[0], b[3] - b[1]) * scale >= args.min_px]
        if not boxes:
            if negatives >= args.neg_frac * n:
                continue
            negatives += 1
        img = Image.open(split_dir / "images" / f"{pf.stem}.jpg").convert("RGB")
        if scale < 1.0:
            img = img.resize((round(width * scale), round(height * scale)))
        img.save(out / "images" / f"{pf.stem}.jpg", quality=90)
        lines = [
            f"0 {(x0 + x1) / 2 / width:.6f} {(y0 + y1) / 2 / height:.6f} {(x1 - x0) / width:.6f} {(y1 - y0) / height:.6f}"
            for x0, y0, x1, y1 in boxes
        ]
        (out / "labels" / f"{pf.stem}.txt").write_text("\n".join(lines))
        kept += 1
        n_boxes += len(boxes)
    print(f"{split_dir.name}: {kept} images ({negatives} with no display), {n_boxes} boxes -> {out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("raw", help="extracted Vistas folder holding training/ and validation/")
    ap.add_argument("--out", required=True)
    ap.add_argument("--train", type=int, default=5000)
    ap.add_argument("--val", type=int, default=500)
    ap.add_argument("--size", type=int, default=1280)
    ap.add_argument("--min-px", type=int, default=8)
    ap.add_argument("--neg-frac", type=float, default=0.1)
    ap.add_argument("--big-ads", action="store_true", help="only images with a medium/large ad, store sign or banner")
    ap.add_argument("--exclude", help="folder of images already used; skip those")
    args = ap.parse_args()

    rng = random.Random(0)
    raw, out = Path(args.raw), Path(args.out).resolve()
    convert(raw / "training", out / "train", args.train, args, rng)
    convert(raw / "validation", out / "val", args.val, args, rng)
    (out / "data.yaml").write_text(f"path: {out}\ntrain: train/images\nval: val/images\nnames:\n  0: roadside_display\n")


if __name__ == "__main__":
    main()
