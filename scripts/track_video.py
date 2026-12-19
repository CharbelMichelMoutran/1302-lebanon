"""Detect and track roadside displays through a drive video: one record per physical display.

Runs the YOLO detector with ByteTrack (via Ultralytics) on every --stride-th frame
(30 fps / 6 = 5 fps by default: enough overlap between frames for the tracker to link
boxes, six times less compute than every frame). ByteTrack gives each display one ID
across frames, so a board seen in 40 frames is counted once.

For each track we keep the best crop = the largest box. That is the closest, most
detailed view: what the classifier reads, and (with GPS) where location v1 is taken.
Tracks seen in fewer than --min-hits frames are dropped: one- or two-frame flickers are
mostly false detections.

Output: data/tracks/<video stem>/tracks.json + crops/<track id>.jpg + gallery.html

Usage: .venv/bin/python scripts/track_video.py runs/detect/runs/drive137_ft/weights/best.pt data/footage/IMG_2604.MOV
"""

import argparse
import html
import json
import subprocess
from pathlib import Path

import cv2
from ultralytics import YOLO

# Phones store video sideways or upside down plus a rotation flag. ffmpeg applies it
# (so our training frames are upright); OpenCV does not, so we rotate frames ourselves.
ROTATE = {-90: cv2.ROTATE_90_CLOCKWISE, 270: cv2.ROTATE_90_CLOCKWISE,
          90: cv2.ROTATE_90_COUNTERCLOCKWISE, -270: cv2.ROTATE_90_COUNTERCLOCKWISE,
          180: cv2.ROTATE_180, -180: cv2.ROTATE_180}


def rotation_of(video: Path) -> int:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream_side_data=rotation", "-of", "csv=p=0", str(video)],
                         capture_output=True, text=True).stdout.strip()
    return int(float(out.splitlines()[0])) if out else 0


def frames(video: Path, stride: int):
    """Yield (seconds, upright frame) for every stride-th frame."""
    cap = cv2.VideoCapture(str(video))
    cap.set(cv2.CAP_PROP_ORIENTATION_AUTO, 0)  # we rotate explicitly, never twice
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    rot = ROTATE.get(rotation_of(video))
    i = 0
    while True:
        if i % stride:
            if not cap.grab():
                break
        else:
            ok, frame = cap.read()
            if not ok:
                break
            yield i / fps, (cv2.rotate(frame, rot) if rot is not None else frame)
        i += 1


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("weights")
    ap.add_argument("video")
    ap.add_argument("--stride", type=int, default=6, help="process every n-th frame")
    ap.add_argument("--imgsz", type=int, default=960)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--min-hits", type=int, default=3)
    ap.add_argument("--pad", type=float, default=0.15, help="context around the crop, as a share of box size")
    args = ap.parse_args()

    video = Path(args.video)
    out = Path("data/tracks") / video.stem
    (out / "crops").mkdir(parents=True, exist_ok=True)
    model = YOLO(args.weights)

    tracks = {}  # id -> {"hits", "first_s", "last_s", "best_area", "best_box", "best_s", "best_conf"}
    for t, frame in frames(video, args.stride):
        r = model.track(frame, persist=True, tracker="bytetrack.yaml", imgsz=args.imgsz, conf=args.conf, verbose=False)[0]
        if r.boxes.id is None:
            continue
        for box, tid, conf in zip(r.boxes.xyxy.tolist(), r.boxes.id.int().tolist(), r.boxes.conf.tolist()):
            area = (box[2] - box[0]) * (box[3] - box[1])
            tr = tracks.setdefault(tid, {"hits": 0, "first_s": t, "best_area": 0})
            tr["hits"] += 1
            tr["last_s"] = t
            if area > tr["best_area"]:
                h, w = r.orig_img.shape[:2]
                px, py = (box[2] - box[0]) * args.pad, (box[3] - box[1]) * args.pad
                x0, y0 = max(0, int(box[0] - px)), max(0, int(box[1] - py))
                x1, y1 = min(w, int(box[2] + px)), min(h, int(box[3] + py))
                crop_path = out / "crops" / f"{tid}.jpg"
                cv2.imwrite(str(crop_path), r.orig_img[y0:y1, x0:x1])
                tr.update(best_area=area, best_box=[round(v, 1) for v in box], best_s=round(t, 2), best_conf=round(conf, 3))

    kept = {tid: tr for tid, tr in tracks.items() if tr["hits"] >= args.min_hits}
    for tid in set(tracks) - set(kept):
        (out / "crops" / f"{tid}.jpg").unlink(missing_ok=True)
    rows = [{"track_id": tid, "crop": f"crops/{tid}.jpg", **{k: (round(v, 2) if isinstance(v, float) else v)
            for k, v in tr.items() if k != "best_area"}} for tid, tr in sorted(kept.items(), key=lambda kv: kv[1]["first_s"])]
    (out / "tracks.json").write_text(json.dumps(rows, indent=1))

    cards = "".join(
        f'<figure><img src="{html.escape(r["crop"])}"><figcaption>#{r["track_id"]} · {r["best_s"]:.0f}s · '
        f'{r["hits"]} frames · conf {r["best_conf"]}</figcaption></figure>' for r in rows
    )
    (out / "gallery.html").write_text(
        "<!doctype html><meta charset=utf-8><title>Tracked displays</title><style>body{font-family:sans-serif;"
        "display:flex;flex-wrap:wrap;gap:8px}figure{margin:0;width:220px}img{width:220px;height:160px;"
        f"object-fit:contain;background:#222}}figcaption{{font-size:12px}}</style>{cards}"
    )
    print(f"{len(tracks)} tracks, {len(kept)} with >= {args.min_hits} hits -> {out}/tracks.json, gallery.html")


if __name__ == "__main__":
    main()
