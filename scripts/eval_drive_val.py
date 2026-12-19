"""Compare a YOLO model with the DINO pre-labels on the held-out drive frames.

Same frames as make_yolo_dataset.py's validation split (the last --val labeled frames of
the video), same 40 px rule on the ground truth, so both models are graded against the
same answer key. Predictions under the size rule are dropped too: we deliberately don't
want far-away boxes. Reports AP@50, precision/recall at a few YOLO confidence cutoffs,
and recall by box size (medium+large recall is the decision metric, see CLAUDE.md).

--extra NAME=data/pred_x/detections.json scores other runs (e.g. Gemini via
predict_autolabel.py) on the same frames.

Usage: .venv/bin/python scripts/eval_drive_val.py runs/detect/runs/drive192_vistas/weights/best.pt [--imgsz 960]
"""

import argparse
import json
import sys
from pathlib import Path

from ultralytics import YOLO

sys.path.insert(0, str(Path(__file__).parent))
from evaluate import evaluate  # noqa: E402


def big_enough(box, min_px) -> bool:
    return min(box[2] - box[0], box[3] - box[1]) >= min_px


def report(name, r) -> None:
    sizes = "  ".join(f"{k.split()[0]} {f}/{t}" for k, (f, t) in r["recall_by_size"].items())
    print(f"{name:<14}pred {r['pred']:4}  TP {r['tp']:3}  P {r['precision']:.2f}  R {r['recall']:.2f}  AP50 {r['ap50']:.2f}   {sizes}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("weights")
    ap.add_argument("--video", default="IMG_2603")
    ap.add_argument("--prelabels", default="data/prelabels_drive/detections.json")
    ap.add_argument("--val", type=int, default=15)
    ap.add_argument("--min-px", type=float, default=40)
    ap.add_argument("--imgsz", type=int, default=960)
    ap.add_argument("--extra", nargs="*", default=[], help="NAME=detections.json of other runs to score")
    args = ap.parse_args()

    labels = json.loads(Path(f"data/drive_labels/{args.video}.json").read_text())
    val = sorted(k for k, v in labels.items() if v["labeled"])[-args.val:]
    gt = {k: {"boxes": [b[:4] for b in labels[k]["boxes"] if big_enough(b, args.min_px)], "area": 0} for k in val}

    def load(path):
        return {Path(r["file"]).stem.replace(".", "-"): r["detections"] for r in json.loads(Path(path).read_text())}

    dino = load(args.prelabels)
    extra = {name: load(path) for name, _, path in (e.partition("=") for e in args.extra)}
    model = YOLO(args.weights)
    yolo = {}
    for k in val:
        stem, _, tenth = k.rpartition("-")
        r = model.predict(f"data/frames/{args.video}/{stem}.{tenth}.jpg", imgsz=args.imgsz, conf=0.05, verbose=False)[0]
        gt[k]["area"] = r.orig_shape[0] * r.orig_shape[1]
        yolo[k] = [{"box": b, "score": float(c)} for b, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]

    def rows(preds, cutoff=0.0):
        return [{"id": k, "detections": [d for d in preds.get(k, []) if big_enough(d["box"], args.min_px) and d["score"] >= cutoff]}
                for k in val]

    print(f"{len(val)} frames ({val[0]} -> {val[-1]}), {sum(len(g['boxes']) for g in gt.values())} boxes >= {args.min_px:g} px\n")
    report("DINO", evaluate(gt, rows(dino)))
    report("YOLO", evaluate(gt, rows(yolo)))
    for name, preds in extra.items():
        report(name, evaluate(gt, rows(preds)))
    for c in (0.15, 0.25, 0.35):
        report(f"YOLO@{c}", evaluate(gt, rows(yolo, c)))


if __name__ == "__main__":
    main()
