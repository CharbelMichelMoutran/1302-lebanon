"""Turn model pre-labels on unlabeled photos into a YOLO training set (distillation).

The teacher is the DINO + YOLO ensemble. Raw merged pre-labels are too noisy to train on
(DINO at 0.15 has precision ~0.45), so a box is kept only if it is confident:
  - YOLO score >= --yolo-conf, or
  - DINO-base score >= --dino-conf, or
  - DINO-tiny and DINO-base both found it (IoU >= 0.5).
Kept boxes are merged with class-agnostic NMS. The 40 px rule is applied relative to the
image size (40 px on a 3840 px long side), so far-away boxes are dropped like everywhere else.

Usage: .venv/bin/python scripts/pseudo_labels.py --src data/mapillary_train --out data/yolo_mtrain_pseudo
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from evaluate import iou  # noqa: E402

MIN_SHARE = 40 / 3840  # the 40 px rule, as a share of the image's long side


def load(run: str) -> dict:
    return {r["id"]: r for r in json.loads((Path(run) / "detections.json").read_text())}


def nms(boxes: list, thr: float = 0.5) -> list:
    kept = []
    for b in sorted(boxes, key=lambda b: -b[4]):
        if all(iou(b, k) < thr for k in kept):
            kept.append(b)
    return kept


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tiny", default="data/zeroshot_mtrain_tiny15")
    ap.add_argument("--base", default="data/zeroshot_mtrain_base15")
    ap.add_argument("--yolo", default="data/pred_mtrain_yolo")
    ap.add_argument("--yolo-conf", type=float, default=0.25)
    ap.add_argument("--dino-conf", type=float, default=0.30)
    args = ap.parse_args()

    tiny, base, yolo = load(args.tiny), load(args.base), load(args.yolo)
    out = Path(args.out).resolve()
    (out / "images").mkdir(parents=True, exist_ok=True)
    (out / "labels").mkdir(parents=True, exist_ok=True)
    n_img = n_box = 0
    for mid, row in yolo.items():
        boxes = [d["box"] + [d["score"]] for d in row["detections"] if d["score"] >= args.yolo_conf]
        b_dets, t_dets = base.get(mid, {}).get("detections", []), tiny.get(mid, {}).get("detections", [])
        for d in b_dets:
            agreed = any(iou(d["box"], t["box"]) >= 0.5 for t in t_dets)
            if d["score"] >= args.dino_conf or agreed:
                boxes.append(d["box"] + [d["score"]])
        src = Path(args.src) / row["area"] / row["file"]
        w, h = Image.open(src).size
        min_side = MIN_SHARE * max(w, h)
        boxes = [b for b in nms(boxes) if min(b[2] - b[0], b[3] - b[1]) >= min_side]
        shutil.copy(src, out / "images" / src.name)
        (out / "labels" / f"{src.stem}.txt").write_text("\n".join(
            f"0 {(b[0] + b[2]) / 2 / w:.6f} {(b[1] + b[3]) / 2 / h:.6f} {(b[2] - b[0]) / w:.6f} {(b[3] - b[1]) / h:.6f}"
            for b in boxes))
        n_img += 1
        n_box += len(boxes)
    print(f"{n_img} images, {n_box} pseudo-label boxes -> {out}")


if __name__ == "__main__":
    main()
