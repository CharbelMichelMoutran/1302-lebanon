"""Run a trained YOLO model on the Mapillary test photos and write detections.json.

Same output format as detect_zero_shot.py, so scripts/evaluate.py scores both the same way.
A low confidence cutoff keeps the full precision-recall curve for AP@50.

Usage: .venv/bin/python scripts/predict_yolo.py runs/arslan_y11n/weights/best.pt --out data/pred_arslan_y11n [--imgsz 1280] [--src data/mapillary]
"""

import argparse
import json
from pathlib import Path

from ultralytics import YOLO



def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("weights")
    ap.add_argument("--out", required=True)
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--conf", type=float, default=0.05)
    ap.add_argument("--src", default="data/mapillary", help="folder of <group>/metadata.json + images")
    args = ap.parse_args()

    model = YOLO(args.weights)
    rows = []
    for meta_file in sorted(Path(args.src).glob("*/metadata.json")):
        area = meta_file.parent.name
        for meta in json.loads(meta_file.read_text()):
            result = model.predict(meta_file.parent / meta["file"], imgsz=args.imgsz, conf=args.conf, verbose=False)[0]
            dets = [
                {"box": [round(v, 1) for v in box.tolist()], "score": round(float(score), 3), "label": "roadside_display"}
                for box, score in zip(result.boxes.xyxy.cpu(), result.boxes.conf.cpu())
            ]
            rows.append({**meta, "area": area, "detections": dets})

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "detections.json").write_text(json.dumps(rows, indent=2))
    print(f"{len(rows)} images, {sum(len(r['detections']) for r in rows)} boxes -> {out / 'detections.json'}")


if __name__ == "__main__":
    main()
