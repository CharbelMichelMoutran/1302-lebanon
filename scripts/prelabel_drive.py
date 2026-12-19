"""Model-assisted labeling: replace the DINO pre-labels on not-yet-labeled drive frames
with boxes from our fine-tuned YOLO model.

Only frames NOT marked "labeled" in data/drive_labels/<video>.json are touched, so
hand-checked work is never overwritten. The human still reviews every frame; the point
is that correcting a better guess is faster than correcting a worse one.

Usage: .venv/bin/python scripts/prelabel_drive.py runs/detect/runs/drive53_ft/weights/best.pt IMG_2603 [--conf 0.25] [--dry-run]
"""

import argparse
import json
import sys
import tempfile
from pathlib import Path

from PIL import Image
from roboflow import Roboflow
from ultralytics import YOLO

sys.path.insert(0, str(Path(__file__).parent))
from upload_roboflow import load_key, voc_xml  # noqa: E402

PROJECT = "lebanon-roadside-displays"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("weights")
    ap.add_argument("video")
    ap.add_argument("--conf", type=float, default=0.25, help="pre-label cutoff: lean low, deleting is faster than drawing")
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--dry-run", action="store_true", help="predict and count, upload nothing")
    args = ap.parse_args()

    labels = json.loads(Path(f"data/drive_labels/{args.video}.json").read_text())
    todo = sorted(k for k, v in labels.items() if not v["labeled"])
    model = YOLO(args.weights)
    project = None if args.dry_run else Roboflow(api_key=load_key()).workspace().project(PROJECT)

    total = 0
    with tempfile.TemporaryDirectory() as tmp:
        for name in todo:
            stem, _, tenth = name.rpartition("-")  # Roboflow turned "t0086.0" into "t0086-0"
            image_path = Path("data/frames") / args.video / f"{stem}.{tenth}.jpg"
            result = model.predict(image_path, imgsz=args.imgsz, conf=args.conf, verbose=False)[0]
            boxes = result.boxes.xyxy.cpu().tolist()
            total += len(boxes)
            if project:
                width, height = Image.open(image_path).size
                xml = Path(tmp) / f"{image_path.stem}.xml"
                xml.write_text(voc_xml(image_path.name, width, height, boxes))
                project.single_upload(image_id=labels[name]["id"], annotation_path=str(xml), annotation_overwrite=True)
            print(f"{name}: {len(boxes)} boxes")
    print(f"{len(todo)} frames, {total} pre-label boxes{' (dry run, nothing uploaded)' if args.dry_run else ''}")


if __name__ == "__main__":
    main()
