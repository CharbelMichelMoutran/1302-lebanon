"""Merge several zero-shot runs into one over-eager set of pre-labels.

Deleting a wrong box is cheaper for a labeler than drawing a missed one, so we take the
union of all runs and only collapse boxes that overlap (class-agnostic NMS).

Usage: .venv/bin/python scripts/merge_prelabels.py data/zeroshot_tiny15 data/zeroshot_base15 --out data/prelabels
"""

import argparse
import json
from pathlib import Path

import torch
from torchvision.ops import nms

NMS_IOU = 0.5


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", help="directories containing detections.json")
    ap.add_argument("--out", default="data/prelabels")
    args = ap.parse_args()

    merged = {}
    for run in args.runs:
        for row in json.loads((Path(run) / "detections.json").read_text()):
            key = (row["area"], row["file"])
            merged.setdefault(key, {**row, "detections": []})["detections"].extend(row["detections"])

    rows = []
    for row in merged.values():
        dets = row["detections"]
        if dets:
            boxes = torch.tensor([d["box"] for d in dets])
            scores = torch.tensor([d["score"] for d in dets])
            dets = [dets[i] for i in nms(boxes, scores, NMS_IOU).tolist()]
        rows.append({**row, "detections": dets})

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "detections.json").write_text(json.dumps(rows, indent=2))
    total = sum(len(r["detections"]) for r in rows)
    print(f"{len(rows)} images, {total} pre-label boxes -> {out / 'detections.json'}")


if __name__ == "__main__":
    main()
