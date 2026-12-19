"""Re-run the worker on already-uploaded segments, one at a time in recording order.

Used after a worker fix (e.g. auto-orientation). Processing is idempotent (each run first
deletes what an earlier run wrote for that segment), so this is safe to repeat. Sequential on
purpose: matching reads the boards near a segment and then writes, so two segments of the same
street processed at the same time could both create the same board.

Usage: .venv/bin/python scripts/reprocess.py [drive-id-prefix ...]   (default: every segment)
"""

import subprocess
import sys

from worker.pipeline.db import Supabase

GCLOUD = "/opt/homebrew/bin/gcloud"


def main() -> None:
    db = Supabase()
    segs = db.select("segments", {"select": "id,drive_id,idx,started_at", "order": "started_at"})
    if len(sys.argv) > 1:
        segs = [s for s in segs if any(s["drive_id"].startswith(p) for p in sys.argv[1:])]
    for n, s in enumerate(segs, 1):
        db.update("segments", {"id": s["id"]}, {"status": "uploaded", "error": None})
        r = subprocess.run([GCLOUD, "run", "jobs", "execute", "worker", "--region=europe-west3", "--wait",
                            f"--update-env-vars=SEGMENT_ID={s['id']}"], capture_output=True, text=True)
        status = db.select("segments", {"select": "status,error", "id": f"eq.{s['id']}"})[0]
        print(f"[{n}/{len(segs)}] drive {s['drive_id'][:8]} seg {s['idx']}: {status['status']} {status['error'] or ''}"
              + ("" if r.returncode == 0 else f" (gcloud exit {r.returncode})"), flush=True)


if __name__ == "__main__":
    main()
