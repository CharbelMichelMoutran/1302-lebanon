"""Download the hand-corrected boxes of one drive's frames from Roboflow.

Writes data/drive_labels/<video>.json ({roboflow name stem: {"id", "labeled", "boxes"}}),
the input of make_yolo_dataset.py. Roboflow returns center-format boxes (sometimes as
strings); they are stored as [x0, y0, x1, y1, label] in original pixels.

A frame whose boxes are still identical to the DINO pre-labels is marked labeled=false:
it was most likely never reviewed (13 such frames in IMG_2603).

Usage: .venv/bin/python scripts/fetch_drive_labels.py IMG_2604 --prelabels data/prelabels_2604/detections_min40.json
"""

import argparse
import ast
import json
import sys
from pathlib import Path

from roboflow import Roboflow

sys.path.insert(0, str(Path(__file__).parent))
from evaluate import iou  # noqa: E402
from upload_roboflow import all_images, load_key  # noqa: E402

PROJECT = "lebanon-roadside-displays"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--prelabels", required=True, help="detections.json that was uploaded as pre-labels")
    args = ap.parse_args()

    project = Roboflow(api_key=load_key()).workspace().project(PROJECT)
    images = sorted(
        (x for x in all_images(project, ["id", "name"]) if x["name"].startswith(args.video + "_")),
        key=lambda x: x["name"],
    )
    pre = {Path(r["file"]).stem.replace(".", "-"): [d["box"] for d in r["detections"]]
           for r in json.loads(Path(args.prelabels).read_text())}

    out, unreviewed = {}, []
    for x in images:
        annotation = project.image(x["id"]).get("annotation")
        annotation = ast.literal_eval(annotation) if isinstance(annotation, str) else (annotation or {})
        boxes = []
        for b in annotation.get("boxes", []):
            cx, cy, w, h = (float(b[k]) for k in ("x", "y", "width", "height"))
            boxes.append([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, b["label"]])
        name = x["name"].rsplit(".", 1)[0]
        guess = pre.get(name, [])
        same = len(boxes) == len(guess) and all(any(iou(b[:4], g) > 0.8 for g in guess) for b in boxes)
        if same:
            unreviewed.append(name)
        out[name] = {"id": x["id"], "labeled": not same, "boxes": boxes}

    path = Path(f"data/drive_labels/{args.video}.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1))
    print(f"{len(out)} frames, {sum(len(v['boxes']) for v in out.values())} boxes -> {path}")
    print(f"{len(unreviewed)} still identical to the pre-labels (marked unlabeled): {unreviewed}")


if __name__ == "__main__":
    main()
