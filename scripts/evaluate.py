"""Score detection runs against the hand-labeled Lebanese test set.

Ground truth: a Roboflow COCO export (traffic_sign merged into roadside_display).
Predictions: any detections.json written by our scripts (boxes in original-image pixels).

A prediction is a true positive if it overlaps an unmatched ground-truth box with IoU >= 0.5
(greedy matching, highest score first). Reports precision, recall and F1 at the run's own
threshold, AP@50 over all scores, and recall by box size, since distant displays are small.

Usage: .venv/bin/python scripts/evaluate.py data/testset_v1/test data/zeroshot_tiny data/zeroshot_base ...
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

IOU_MATCH = 0.5
# The detector has one class for now. Roboflow keeps `traffic_sign` as a separate label
# (useful later for signage studies); here every labeled class counts as `roadside_display`.
CLASSES = {"roadside_display", "traffic_sign"}
# Box area as a share of the image: small displays are the far-away ones.
SIZE_BUCKETS = [("small <0.5%", 0.005), ("medium 0.5-3%", 0.03), ("large >3%", 1.0)]


def iou(a, b) -> float:
    ix0, iy0, ix1, iy1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union else 0.0


def load_ground_truth(split_dir: Path):
    """Return {mapillary_id: {"boxes": [...], "area": image_area}}. Roboflow renames files to <id>_jpg.rf.<hash>.jpg."""
    coco = json.loads((split_dir / "_annotations.coco.json").read_text())
    cat_ids = {c["id"] for c in coco["categories"] if c["name"] in CLASSES}
    images = {}
    for img in coco["images"]:
        mid = img["file_name"].split("_jpg")[0]
        images[img["id"]] = mid
    gt = {mid: {"boxes": [], "area": 0} for mid in images.values()}
    for img in coco["images"]:
        gt[images[img["id"]]]["area"] = img["width"] * img["height"]
    for ann in coco["annotations"]:
        if ann["category_id"] in cat_ids:
            x, y, w, h = ann["bbox"]
            gt[images[ann["image_id"]]]["boxes"].append([x, y, x + w, y + h])
    return gt


def evaluate(gt, rows):
    preds = {r["id"]: r["detections"] for r in rows}
    scored = []  # (score, is_tp) for every prediction
    matched_sizes = defaultdict(lambda: [0, 0])  # bucket -> [found, total]
    for mid, g in gt.items():
        dets = sorted(preds.get(mid, []), key=lambda d: -d["score"])
        taken = set()
        for d in dets:
            best, best_iou = None, IOU_MATCH
            for i, box in enumerate(g["boxes"]):
                if i not in taken and iou(d["box"], box) >= best_iou:
                    best, best_iou = i, iou(d["box"], box)
            if best is not None:
                taken.add(best)
            scored.append((d["score"], best is not None))
        for i, box in enumerate(g["boxes"]):
            share = (box[2] - box[0]) * (box[3] - box[1]) / g["area"]
            bucket = next(name for name, limit in SIZE_BUCKETS if share < limit)
            matched_sizes[bucket][1] += 1
            matched_sizes[bucket][0] += i in taken

    n_gt = sum(len(g["boxes"]) for g in gt.values())
    tp = sum(is_tp for _, is_tp in scored)
    fp = len(scored) - tp
    precision = tp / len(scored) if scored else 0.0
    recall = tp / n_gt if n_gt else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    # AP@50: area under the precision-recall curve as the score threshold sweeps down.
    scored.sort(key=lambda s: -s[0])
    ap, hits, prev_recall = 0.0, 0, 0.0
    precisions, recalls = [], []
    for k, (_, is_tp) in enumerate(scored, 1):
        hits += is_tp
        precisions.append(hits / k)
        recalls.append(hits / n_gt)
    for k in range(len(precisions) - 2, -1, -1):  # make precision monotonically decreasing
        precisions[k] = max(precisions[k], precisions[k + 1])
    for p, r in zip(precisions, recalls):
        ap += p * (r - prev_recall)
        prev_recall = r

    return {
        "gt": n_gt, "pred": len(scored), "tp": tp, "fp": fp, "fn": n_gt - tp,
        "precision": precision, "recall": recall, "f1": f1, "ap50": ap,
        "recall_by_size": {name: matched_sizes[name] for name, _ in SIZE_BUCKETS},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("gt_dir", help="Roboflow COCO split directory with _annotations.coco.json")
    ap.add_argument("runs", nargs="+", help="directories containing detections.json")
    args = ap.parse_args()

    gt = load_ground_truth(Path(args.gt_dir))
    print(f"ground truth: {len(gt)} images, {sum(len(g['boxes']) for g in gt.values())} boxes, "
          f"{sum(1 for g in gt.values() if not g['boxes'])} with no displays\n")
    header = f"{'run':<22}{'pred':>6}{'TP':>5}{'FP':>5}{'FN':>5}{'prec':>7}{'recall':>8}{'F1':>6}{'AP50':>7}   recall by size"
    print(header)
    for run in args.runs:
        r = evaluate(gt, json.loads((Path(run) / "detections.json").read_text()))
        sizes = "  ".join(f"{k.split()[0]} {f}/{t}" for k, (f, t) in r["recall_by_size"].items())
        print(f"{Path(run).name:<22}{r['pred']:>6}{r['tp']:>5}{r['fp']:>5}{r['fn']:>5}"
              f"{r['precision']:>7.2f}{r['recall']:>8.2f}{r['f1']:>6.2f}{r['ap50']:>7.2f}   {sizes}")


if __name__ == "__main__":
    main()
