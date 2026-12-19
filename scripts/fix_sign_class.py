"""One-off fix: traffic signs added to the test set were saved as `roadside_display`.

Boxes in test set v2 that did not exist in v1 are the newly added signs (verified by eye
from a contact sheet). For each affected image, re-send its full annotation with those
boxes as `traffic_sign` and every v1 box unchanged, overwriting the old annotation.
Test set v2 in Roboflow keeps the pre-fix state, so this is reversible.

Usage: .venv/bin/python scripts/fix_sign_class.py [--only <mapillary_id>]
"""

import argparse
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image
from roboflow import Roboflow

sys.path.insert(0, str(Path(__file__).parent))
from evaluate import iou, load_ground_truth  # noqa: E402

PROJECT = "lebanon-roadside-displays"


def load_key() -> str:
    for line in Path(".env").read_text().splitlines():
        if line.startswith("ROBOFLOW_API_KEY="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("ROBOFLOW_API_KEY missing from .env")


def voc_xml(filename: str, width: int, height: int, labeled_boxes: list) -> str:
    objects = "".join(
        f"<object><name>{cls}</name><bndbox><xmin>{x0:.2f}</xmin><ymin>{y0:.2f}</ymin>"
        f"<xmax>{x1:.2f}</xmax><ymax>{y1:.2f}</ymax></bndbox></object>"
        for cls, (x0, y0, x1, y1) in labeled_boxes
    )
    return (
        f"<annotation><filename>{escape(filename)}</filename>"
        f"<size><width>{width}</width><height>{height}</height><depth>3</depth></size>{objects}</annotation>"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="fix a single image first, to verify")
    args = ap.parse_args()

    v1 = load_ground_truth(Path("data/testset_v1/test"))
    v2 = load_ground_truth(Path("data/testset_v2/test"))
    project = Roboflow(api_key=load_key()).workspace().project(PROJECT)
    ids = {r["name"].rsplit(".", 1)[0]: r["id"] for r in project.search(limit=100, fields=["id", "name"])}

    with tempfile.TemporaryDirectory() as tmp:
        for mid, g in v2.items():
            if args.only and mid != args.only:
                continue
            labeled = [
                ("roadside_display" if any(iou(b, o) > 0.9 for o in v1[mid]["boxes"]) else "traffic_sign", b)
                for b in g["boxes"]
            ]
            n_signs = sum(cls == "traffic_sign" for cls, _ in labeled)
            if not n_signs:
                continue
            width, height = Image.open(next(Path("data/mapillary").glob(f"*/{mid}.jpg"))).size
            xml = Path(tmp) / f"{mid}.xml"
            xml.write_text(voc_xml(f"{mid}.jpg", width, height, labeled))
            project.single_upload(image_id=ids[mid], annotation_path=str(xml), annotation_overwrite=True)
            print(f"{mid}: {n_signs} boxes -> traffic_sign, {len(labeled) - n_signs} kept as roadside_display")


if __name__ == "__main__":
    main()
