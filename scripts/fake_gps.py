"""Write a fake GPS log (recorder format) for a video that was filmed without GPS.

IMG_2603/2604 have no GPS, so to test the worker end to end we pretend the car drove along a
straight line at constant speed, with ~3 m of noise per fix like a real phone. The map
positions are therefore made up; only the pipeline is being tested.

Usage: .venv/bin/python scripts/fake_gps.py data/footage/clips/IMG_2604_300s_60s.MOV data/gps/fake_2604_clip.json
"""

import argparse
import json
import math
import random
import subprocess
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("video")
ap.add_argument("out")
ap.add_argument("--start", default="33.9420,35.5900", help="lat,lon (default: coastal highway at Dbayeh)")
ap.add_argument("--bearing", type=float, default=20.0, help="degrees, 0 = north")
ap.add_argument("--speed", type=float, default=12.0, help="m/s (12 = 43 km/h)")
ap.add_argument("--noise", type=float, default=3.0, help="metres")
ap.add_argument("--started-at", default="2026-12-10T10:00:00+00:00")
args = ap.parse_args()

dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", args.video],
                           capture_output=True, text=True).stdout.strip())
lat0, lon0 = map(float, args.start.split(","))
random.seed(0)
points = []
for s in range(int(dur) + 1):
    d = args.speed * s
    dn, de = d * math.cos(math.radians(args.bearing)), d * math.sin(math.radians(args.bearing))
    dn += random.gauss(0, args.noise)
    de += random.gauss(0, args.noise)
    points.append({"t": s * 1000, "lat": lat0 + dn / 111_320, "lon": lon0 + de / (111_320 * math.cos(math.radians(lat0))),
                   "acc": 5.0, "heading": None, "speed": args.speed})
Path(args.out).parent.mkdir(parents=True, exist_ok=True)
Path(args.out).write_text(json.dumps({"started_at": args.started_at, "points": points}))
print(f"{len(points)} fixes over {dur:.0f}s -> {args.out}")
