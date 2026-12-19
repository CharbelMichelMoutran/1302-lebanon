"""Turn one uploaded segment (video + GPS log) into boards and sightings in Supabase.

    tracks = YOLO + ByteTrack -> merge fragments -> position at the best frame (v1: car GPS,
    no offset) -> match against nearby boards -> new board or new sighting on an existing one
    -> photos to Storage -> statuses.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Optional

import numpy as np

from . import matching, track
from .db import Supabase
from .gps import GpsLog, haversine_m

MIN_HITS = 3          # shorter tracks are mostly flicker; stored hidden
MIN_MEAN_CONF = 0.35
SAMPLE_FRAMES = 8
CROP_PAD = 1.5        # wide crop = box + 1.5x its size on each side (compare variants with --crop-variants)
REMOVED_RADIUS_M = 12.0


@dataclass
class Result:
    tracks: int
    visible: int
    new_boards: int
    matched: int
    ambiguous: int
    possibly_removed: int


def summarize(tr: track.Track, gps: GpsLog, frame_w: int, frame_h: int) -> dict:
    best = tr.best
    fix = gps.at(best.t)
    b = best.box
    return {
        "lat": fix.lat, "lon": fix.lon, "heading": fix.heading,
        "side": tr.side(frame_w),
        "box_height": round((b[3] - b[1]) / frame_h, 4),
        "visible": len(tr.dets) >= MIN_HITS and tr.mean_conf >= MIN_MEAN_CONF,
        # every frame: kept so triangulation (v2) can run later without refilming
        "frames": [{"t": round(d.t, 3), "frame": d.frame, **_fix_dict(gps.at(d.t)), "box": d.box, "conf": d.conf}
                   for d in tr.dets],
    }


def _fix_dict(f) -> dict:
    return {"lat": round(f.lat, 7), "lon": round(f.lon, 7), "acc": f.acc,
            "heading": None if f.heading is None else round(f.heading, 1)}


def process_segment(db: Supabase, model, segment: dict, video: Path, gps: GpsLog,
                    imgsz: int = 1280, stride: int = 6, local_out: Optional[Path] = None,
                    crop_variants: tuple = ()) -> Result:
    # Idempotent: Cloud Run retries a failed job, so first remove anything an earlier attempt
    # wrote for this segment. Boards left without sightings delete themselves (SQL trigger).
    db.delete("sightings", {"segment_id": segment["id"]})
    extra_rot = track.auto_orient(video, model, imgsz=imgsz)
    tracks, fw, fh = track.run_tracking(video, model, imgsz=imgsz, stride=stride, extra_rot=extra_rot)
    merge = track.merge_fragments(tracks, fw)
    summaries = [summarize(tr, gps, fw, fh) for tr in merge]

    # --- match visible tracks against boards already in the database ---
    vis = [i for i, s in enumerate(summaries) if s["visible"]]
    route = _route_points(gps)
    cand = db.rpc("boards_near_points", {
        "lons": [summaries[i]["lon"] for i in vis] + [p[1] for p in route],
        "lats": [summaries[i]["lat"] for i in vis] + [p[0] for p in route],
        "radius_m": matching.RADIUS_M,
    }) if (vis or route) else []
    board_obs = [matching.Obs(c["lat"], c["lon"], c["side"], c["heading_deg"], c["box_height"]) for c in cand]
    new_obs = [matching.Obs(summaries[i]["lat"], summaries[i]["lon"], summaries[i]["side"],
                            summaries[i]["heading"], summaries[i]["box_height"]) for i in vis]
    matches = dict(zip(vis, matching.match(new_obs, board_obs)))

    # --- photos: second pass over the video, decoding only the frames we keep ---
    keep: dict = {}  # frame index -> list of (track index, det, is_best)
    for i, tr in enumerate(merge):
        best = tr.best
        # hidden (weak) tracks keep only their crop, for a human to check later
        sample = tr.sample(SAMPLE_FRAMES) if summaries[i]["visible"] else []
        for d in sample:
            keep.setdefault(d.frame, []).append((i, d, d is best))
        if not any(d is best for d in sample):
            keep.setdefault(best.frame, []).append((i, best, True))
    photos: dict = {i: {"crop": None, "frames": []} for i in range(len(merge))}
    sighting_ids = [str(uuid.uuid4()) for _ in merge]
    prefix = f"{segment['drive_id']}/{segment['id']}"
    for fi, _, frame in track.frames(video, wanted=set(keep), extra_rot=extra_rot):
        for i, d, is_best in keep[fi]:
            base = f"{prefix}/{sighting_ids[i]}"
            if summaries[i]["visible"]:
                n = len(photos[i]["frames"])
                photos[i]["frames"].append(db.upload("photos", f"{base}/frame_{n}.jpg",
                                                     track.jpeg(track.frame_with_box(frame, d.box))))
            if is_best:
                photos[i]["crop"] = db.upload("photos", f"{base}/crop.jpg",
                                              track.jpeg(track.wide_crop(frame, d.box, CROP_PAD)))
                if local_out is not None:
                    for pad in crop_variants:
                        p = local_out / f"{i:03d}_pad{pad}.jpg"
                        p.parent.mkdir(parents=True, exist_ok=True)
                        p.write_bytes(track.jpeg(track.wide_crop(frame, d.box, pad)))

    # --- write boards and sightings ---
    seg_start = gps.started_at
    res = Result(len(merge), len(vis), 0, 0, 0, 0)
    matched_board_ids = set()
    for i, (tr, s) in enumerate(zip(merge, summaries)):
        m = matches.get(i)
        point = f"SRID=4326;POINT({s['lon']} {s['lat']})"
        if m is not None and m.board is not None:
            board_id = cand[m.board]["id"]
            matched_board_ids.add(board_id)
            status = "possible_duplicate" if m.ambiguous else "active"
            db.update("boards", {"id": board_id}, {"status": status})
            res.matched += 1
            res.ambiguous += int(m.ambiguous)
        else:
            board_id = db.insert("boards", {"location": point, "side": s["side"], "visible": s["visible"]})[0]["id"]
            res.new_boards += int(s["visible"])
        db.insert("sightings", {
            "id": sighting_ids[i], "board_id": board_id, "drive_id": segment["drive_id"],
            "segment_id": segment["id"],
            "seen_at": (seg_start + timedelta(seconds=tr.best.t)).isoformat(),
            "location": point, "heading_deg": s["heading"], "side": s["side"],
            "mean_conf": round(tr.mean_conf, 3), "n_frames": len(tr.dets), "box_height": s["box_height"],
            "crop_path": photos[i]["crop"], "frame_paths": photos[i]["frames"], "frames": s["frames"],
        })

    res.possibly_removed = _mark_possibly_removed(db, cand, matched_board_ids, gps)
    return res


def _route_points(gps: GpsLog, every_s: float = 2.0) -> list:
    ts = np.arange(gps.t[0], gps.t[-1] + 1e-9, every_s)
    return [(float(np.interp(t, gps.t, gps.lat)), float(np.interp(t, gps.t, gps.lon))) for t in ts]


def _mark_possibly_removed(db: Supabase, cand: list, matched: set, gps: GpsLog) -> int:
    """A known board the car passed close by, driving the same way as when it was last seen,
    but that this segment didn't see: 'possibly removed' (or hidden behind a truck: a human
    decides). Boards seen again later return to 'active' through matching."""
    n = 0
    for c in cand:
        if c["id"] in matched or c["status"] != "active" or c["heading_deg"] is None:
            continue
        d = haversine_m(gps.lat, gps.lon, c["lat"], c["lon"])
        k = int(np.argmin(d))
        if d[k] > REMOVED_RADIUS_M:
            continue
        h = gps.heading_at(float(gps.t[k]))
        if h is not None and matching.angle_diff(h, c["heading_deg"]) <= 45:
            db.update("boards", {"id": c["id"]}, {"status": "possibly_removed"})
            n += 1
    return n
