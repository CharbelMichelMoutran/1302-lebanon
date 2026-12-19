"""Turn hand-labeled drive frames into a YOLO dataset (one class: roadside_display).

Input: data/drive_labels/<video>.json per video, written from the Roboflow annotations
({roboflow name stem: {"id", "labeled", "boxes": [[x0, y0, x1, y1, label], ...]}}).
Only frames marked "labeled" are used; the rest still carry unchecked pre-labels.

Validation = the last --val labeled frames of the FIRST video, in time order: a contiguous
stretch of road, so near-identical neighbouring frames don't leak between train and val.
The Mapillary test set is never touched here.

Boxes whose shorter side is under --min-px (in original 4K pixels) are dropped from every
frame: far-away displays are not labeled consistently, and the tracker sees each display
up close anyway (agreed rule, see CLAUDE.md).

Usage: .venv/bin/python scripts/make_yolo_dataset.py IMG_2603 IMG_2604 --val 15 --out data/yolo_drive
"""

import argparse
import json
import shutil
from pathlib import Path

from PIL import Image


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("videos", nargs="+")
    ap.add_argument("--val", type=int, default=15)
    ap.add_argument("--min-px", type=float, default=40)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    splits = {"train": [], "val": []}
    for i, video in enumerate(args.videos):
        labels = json.loads(Path(f"data/drive_labels/{video}.json").read_text())
        frames = sorted(k for k, v in labels.items() if v["labeled"])
        if i == 0:
            splits["train"] += [(video, labels, f) for f in frames[: -args.val]]
            splits["val"] += [(video, labels, f) for f in frames[-args.val :]]
        else:
            splits["train"] += [(video, labels, f) for f in frames]

    out = Path(args.out).resolve()
    dropped = kept = 0
    for split, items in splits.items():
        (out / split / "images").mkdir(parents=True, exist_ok=True)
        (out / split / "labels").mkdir(parents=True, exist_ok=True)
        for video, labels, name in items:
            # Roboflow turned the dot in "t0086.0" into a dash; undo it to find the local frame.
            stem, _, tenth = name.rpartition("-")
            src = Path("data/frames") / video / f"{stem}.{tenth}.jpg"
            w, h = Image.open(src).size
            shutil.copy(src, out / split / "images" / src.name)
            lines = []
            for x0, y0, x1, y1, _label in labels[name]["boxes"]:  # every label is roadside_display
                if min(x1 - x0, y1 - y0) < args.min_px:
                    dropped += 1
                    continue
                kept += 1
                lines.append(f"0 {(x0 + x1) / 2 / w:.6f} {(y0 + y1) / 2 / h:.6f} {(x1 - x0) / w:.6f} {(y1 - y0) / h:.6f}")
            (out / split / "labels" / f"{src.stem}.txt").write_text("\n".join(lines))

    (out / "data.yaml").write_text(
        f"path: {out}\ntrain: train/images\nval: val/images\nnames:\n  0: roadside_display\n"
    )
    val = splits["val"]
    print(f"train {len(splits['train'])}, val {len(val)} ({val[0][2]} -> {val[-1][2]}), "
          f"{kept} boxes kept, {dropped} under {args.min_px:g} px dropped -> {out}")


if __name__ == "__main__":
    main()
