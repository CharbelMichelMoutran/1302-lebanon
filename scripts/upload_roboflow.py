"""Upload the Mapillary test images to Roboflow with Grounding DINO boxes as pre-labels.

Every box becomes class `roadside_display` (one detector class, see docs/taxonomy.md).
The Mapillary set goes to the TEST split (the fixed exam, never trained on); drive frames go to TRAIN.
The pre-labels are only a starting point; a human corrects every image (docs/labeling-guide.md).

Usage: .venv/bin/python scripts/upload_roboflow.py --project lebanon-roadside-displays [--detections data/prelabels/detections.json]
"""

import argparse
import json
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image
from roboflow import Roboflow

CLASS = "roadside_display"


def load_key() -> str:
    for line in Path(".env").read_text().splitlines():
        if line.startswith("ROBOFLOW_API_KEY="):
            key = line.split("=", 1)[1].strip()
            if key and key != "paste-your-key-here":
                return key
    raise SystemExit("ROBOFLOW_API_KEY missing from .env")


def all_images(project, fields) -> list:
    """Every image in the project. One search call returns at most 250, so page through."""
    rows, offset = [], 0
    while batch := project.search(limit=100, offset=offset, fields=fields):
        rows += batch
        offset += len(batch)
    return rows


def voc_xml(filename: str, width: int, height: int, boxes: list) -> str:
    """Pascal VOC annotation, one of the formats Roboflow imports directly."""
    objects = "".join(
        f"<object><name>{CLASS}</name><bndbox>"
        f"<xmin>{int(x0)}</xmin><ymin>{int(y0)}</ymin><xmax>{int(x1)}</xmax><ymax>{int(y1)}</ymax>"
        f"</bndbox></object>"
        for x0, y0, x1, y1 in boxes
    )
    return (
        f"<annotation><filename>{escape(filename)}</filename>"
        f"<size><width>{width}</width><height>{height}</height><depth>3</depth></size>"
        f"{objects}</annotation>"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True, help="Roboflow project id (the slug in its URL)")
    ap.add_argument("--detections", default="data/prelabels/detections.json")
    ap.add_argument("--src", default="data/mapillary", help="folder holding <area>/<file> images")
    ap.add_argument("--split", default="test", choices=["train", "valid", "test"])
    ap.add_argument("--batch", default="mapillary-test-60")
    ap.add_argument("--skip-existing", action="store_true", help="skip images already in the project (resume a partial upload)")
    args = ap.parse_args()

    project = Roboflow(api_key=load_key()).workspace().project(args.project)
    rows = json.loads(Path(args.detections).read_text())
    if args.skip_existing:
        # Roboflow replaces dots in the file stem with dashes (t0086.0.jpg -> t0086-0.jpg)
        existing = {r["name"].rsplit(".", 1)[0] for r in all_images(project, ["name"])}
        rows = [r for r in rows if Path(r["file"]).stem.replace(".", "-") not in existing]
        print(f"{len(rows)} images left to upload")

    with tempfile.TemporaryDirectory() as tmp:
        for r in rows:
            image_path = Path(args.src) / r["area"] / r["file"]
            width, height = Image.open(image_path).size
            xml_path = Path(tmp) / f"{image_path.stem}.xml"
            xml_path.write_text(voc_xml(image_path.name, width, height, [d["box"] for d in r["detections"]]))
            project.upload(
                image_path=str(image_path),
                annotation_path=str(xml_path),
                split=args.split,
                batch_name=args.batch,
                tag_names=[r["area"], "prelabel-dino-merged"],
            )
            print(f"uploaded {r['area']}/{r['file']} with {len(r['detections'])} pre-labels")


if __name__ == "__main__":
    main()
