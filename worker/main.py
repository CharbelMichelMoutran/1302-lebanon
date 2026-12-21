"""Worker entry point.

Cloud Run job (one execution per uploaded segment):
    SEGMENT_ID=<uuid> python -m worker.main job
Local test on a video file + GPS log, writing to the real Supabase project:
    python -m worker.main local data/footage/clips/IMG_2604_300s_60s.MOV data/gps/fake.json --crop-variants 0 1.5 3
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import tempfile
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

from ultralytics import YOLO

from .pipeline.db import Supabase
from .pipeline.gps import GpsLog
from .pipeline.process import process_segment

WEIGHTS = os.environ.get("WEIGHTS", str(Path(__file__).resolve().parent.parent / "models/vistas_v2_kaggle/best.pt"))
IMGSZ = int(os.environ.get("IMGSZ", "1280"))


def finish_drive_if_complete(db: Supabase, drive_id: str) -> None:
    db.rpc("finish_drive_if_complete", {"d": drive_id})


def run(db: Supabase, model, segment: dict, video: Path, gps_path: Path, **kw) -> None:
    db.update("segments", {"id": segment["id"]}, {"status": "processing"})
    db.update("drives", {"id": segment["drive_id"]}, {"status": "processing"})
    t0 = time.time()
    try:
        res = process_segment(db, model, segment, video, GpsLog.load(gps_path), imgsz=IMGSZ, **kw)
    except BaseException as e:  # also a cancel/timeout (SIGTERM -> SystemExit, see main): never stay "processing"
        db.update("segments", {"id": segment["id"]}, {"status": "failed", "error": f"{type(e).__name__}: {e}"[:500]})
        finish_drive_if_complete(db, segment["drive_id"])
        raise
    db.update("segments", {"id": segment["id"]}, {"status": "done"})
    finish_drive_if_complete(db, segment["drive_id"])
    print(f"segment {segment['id']}: {res} in {time.time() - t0:.0f}s")


def job() -> None:
    db = Supabase()
    seg = db.select("segments", {"id": f"eq.{os.environ['SEGMENT_ID']}", "select": "*"})[0]
    with tempfile.TemporaryDirectory() as tmp:
        video, gps = Path(tmp) / "video", Path(tmp) / "gps.json"
        db.download("uploads", seg["video_path"], video)
        db.download("uploads", seg["gps_path"], gps)
        run(db, YOLO(WEIGHTS), seg, video, gps)


def local(args) -> None:
    db = Supabase()
    gps = GpsLog.load(Path(args.gps))
    now = datetime.now(timezone.utc).isoformat()
    drive = db.insert("drives", {"device": "local-test", "finished_at": now})[0]
    seg = db.insert("segments", {"drive_id": drive["id"], "idx": 0, "started_at": gps.started_at.isoformat(),
                                 "video_path": f"local/{Path(args.video).name}", "gps_path": f"local/{Path(args.gps).name}",
                                 "status": "uploaded"})[0]
    out = Path(args.out) / drive["id"]
    run(db, YOLO(WEIGHTS), seg, Path(args.video), Path(args.gps), stride=args.stride,
        local_out=out, crop_variants=tuple(args.crop_variants))
    print(f"drive {drive['id']}; crop variants (if any) in {out}")


def _on_sigterm(signum, frame) -> None:
    raise SystemExit("cancelled (SIGTERM)")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("job")
    lo = sub.add_parser("local")
    lo.add_argument("video")
    lo.add_argument("gps")
    lo.add_argument("--stride", type=int, default=6)
    lo.add_argument("--out", default="data/worker_local")
    lo.add_argument("--crop-variants", type=float, nargs="*", default=[])
    args = ap.parse_args()
    # Cloud Run stops a cancelled or timed-out job with SIGTERM. Turn it into an exception so
    # run() marks the segment failed and the drive doesn't stay "processing" forever.
    signal.signal(signal.SIGTERM, _on_sigterm)
    # INFO: shows each tiebreak decision in the Cloud Run logs; httpx/openai chatter stays quiet
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        job() if args.cmd == "job" else local(args)
    except Exception:
        traceback.print_exc()
        raise SystemExit(1)


if __name__ == "__main__":
    main()
