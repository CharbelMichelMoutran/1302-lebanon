"""Turn one uploaded segment (video + GPS log) into boards and sightings in Supabase.

    tracks = YOLO + ByteTrack -> merge fragments -> position at the best frame (v1: car GPS,
    no offset) -> match against nearby boards -> new board or new sighting on an existing one
    -> photos to Storage -> Astra describes each visible crop -> Decree 1302 flags -> statuses.
"""

from __future__ import annotations

import logging
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from . import matching, track, triangulate
from .classify import classify, draw_box, same_board
from .db import Supabase
from .flags import update_flags
from .gps import GpsLog, haversine_m, offset_point

log = logging.getLogger(__name__)

MIN_HITS = 3          # shorter tracks are mostly flicker; stored hidden
MIN_MEAN_CONF = 0.35
SAMPLE_FRAMES = 8
CROP_PAD = 1.5        # wide crop = box + 1.5x its size on each side (compare variants with --crop-variants)
REMOVED_RADIUS_M = 12.0
# Fallback when triangulation fails: shift the car position this far toward the board's side.
# A guess (Lebanon drives on the right, so left-side boards are across the road), for the map
# only; matching always uses the car position.
SIDE_OFFSET_M = {"right": 5.0, "left": 8.0}
CLASSIFY_WORKERS = 8  # parallel model calls: each takes seconds, mostly waiting on the network


def _classify_all(crops: dict) -> dict:
    """track index -> (attributes, model) for each crop (BGR, box drawn). A failed call leaves
    that board unclassified (grey on the map) instead of failing the whole segment."""
    if not crops or not os.environ.get("OPENAI_API_KEY"):
        return {}
    from openai import OpenAI
    client = OpenAI()

    def one(item):
        i, img = item
        try:
            r = classify(img, client)
            return i, (r.attributes, r.model)
        except Exception as e:  # noqa: BLE001 - any API/parse error: leave unclassified
            log.warning("classify failed for track %s: %s", i, e)
            return i, None

    with ThreadPoolExecutor(CLASSIFY_WORKERS) as ex:
        return {i: r for i, r in ex.map(one, crops.items()) if r is not None}


def _tiebreak(db: Supabase, matches: dict, cand: list, crops: dict) -> dict:
    """Close matching calls -> the vision model compares the new crop with the candidate board's
    newest crop (both boxed). Rules for what to do with the answer: matching.resolve_close_calls."""
    if not os.environ.get("OPENAI_API_KEY"):
        return matches
    from openai import OpenAI
    client = OpenAI()
    board_crops: dict = {}

    def board_crop(j):
        if j not in board_crops:
            c = cand[j]
            img = cv2.imdecode(np.frombuffer(db.photo(c["crop_path"]), np.uint8), cv2.IMREAD_COLOR)
            if c.get("crop_box"):
                h, w = img.shape[:2]
                b = c["crop_box"]
                img = draw_box(img, (b[0] * w, b[1] * h, b[2] * w, b[3] * h))
            board_crops[j] = img
        return board_crops[j]

    def ask(i, j):
        # without the candidate's box the model can't tell which object to compare ("no red box")
        if i not in crops or not cand[j].get("crop_path") or not cand[j].get("crop_box"):
            return None
        try:
            r = same_board(crops[i], board_crop(j), client)
            log.info("tiebreak track %s vs board %s: %s (%s)", i, cand[j]["id"], r["same"], r["reason"])
            return r["same"]
        except Exception as e:  # noqa: BLE001 - leave the call as it was
            log.warning("tiebreak failed for track %s: %s", i, e)
            return None

    return matching.resolve_close_calls(matches, ask)


@dataclass
class Result:
    tracks: int
    visible: int
    new_boards: int
    matched: int
    ambiguous: int
    removed: int
    triangulated: int = 0   # visible boards placed by triangulation (the rest: car position)


def summarize(tr: track.Track, gps: GpsLog, frame_w: int, frame_h: int) -> dict:
    best = tr.best
    fix = gps.at(best.t)
    b = best.box
    frames = [{"t": round(d.t, 3), "frame": d.frame, **_fix_dict(gps.at(d.t)), "box": d.box, "conf": d.conf}
              for d in tr.dets]
    # lat/lon = car position (v1), used for matching; board = where the map puts the board:
    # triangulated when the rays cross, else the car position shifted toward the board's side
    side = tr.side(frame_w)
    tri = triangulate.triangulate(frames, frame_w)
    if tri:
        board = (tri.lat, tri.lon, "triangulated")
    elif fix.heading is not None:
        lat, lon = offset_point(fix.lat, fix.lon, fix.heading + (90 if side == "right" else -90), SIDE_OFFSET_M[side])
        board = (lat, lon, "side_offset")
    else:
        board = None
    return {
        "lat": fix.lat, "lon": fix.lon, "heading": fix.heading, "tri": tri, "board": board,
        "side": side,
        "box_height": round((b[3] - b[1]) / frame_h, 4),
        "visible": len(tr.dets) >= MIN_HITS and tr.mean_conf >= MIN_MEAN_CONF,
        # every frame: kept so location can be recomputed later without refilming
        "frames": frames,
    }


def _fix_dict(f) -> dict:
    return {"lat": round(f.lat, 7), "lon": round(f.lon, 7), "acc": f.acc,
            "heading": None if f.heading is None else round(f.heading, 1)}


def process_segment(db: Supabase, model, segment: dict, video: Path, gps: GpsLog,
                    imgsz: int = 1280, stride: int = 6, local_out: Optional[Path] = None,
                    crop_variants: tuple = ()) -> Result:
    # Idempotent: a rerun (Cloud Run retry, reprocess) replaces what an earlier run wrote for this
    # segment. The old results are only removed at the very end, after the new ones are written,
    # so a run that dies halfway leaves the old results in place instead of a gap.
    old = [s["id"] for s in db.select("sightings", {"select": "id", "segment_id": f"eq.{segment['id']}"})]
    extra_rot = track.auto_orient(video, model, imgsz=imgsz, phone_up=gps.phone_up)
    tracks, fw, fh = track.run_tracking(video, model, imgsz=imgsz, stride=stride, extra_rot=extra_rot)
    # metres the car moved between two moments: lets merge_fragments join re-IDs while stopped
    def moved(t1: float, t2: float) -> float:
        return float(haversine_m(*_latlon(gps, t1), *_latlon(gps, t2)))

    merge = track.merge_fragments(tracks, fw, moved=moved)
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
    photos: dict = {i: {"crop": None, "frames": [], "crop_box": None} for i in range(len(merge))}
    to_classify: dict = {}  # track index -> crop with the box drawn (visible tracks only)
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
                crop = track.wide_crop(frame, d.box, CROP_PAD)
                photos[i]["crop"] = db.upload("photos", f"{base}/crop.jpg", track.jpeg(crop))
                cb = track.box_in_crop(frame.shape, d.box, CROP_PAD)
                photos[i]["crop_box"] = cb
                if summaries[i]["visible"]:
                    h, w = crop.shape[:2]
                    to_classify[i] = draw_box(crop, (cb[0] * w, cb[1] * h, cb[2] * w, cb[3] * h))
                if local_out is not None:
                    for pad in crop_variants:
                        p = local_out / f"{i:03d}_pad{pad}.jpg"
                        p.parent.mkdir(parents=True, exist_ok=True)
                        p.write_bytes(track.jpeg(track.wide_crop(frame, d.box, pad)))

    # --- stage 2: Astra describes each visible board (in parallel) ---
    classified = _classify_all(to_classify)
    # --- close matching calls: compare photos before deciding new board vs same board ---
    matches = _tiebreak(db, matches, cand, to_classify)

    # --- write boards and sightings ---
    seg_start = gps.started_at
    res = Result(len(merge), len(vis), 0, 0, 0, 0, sum(1 for i in vis if summaries[i]["tri"]))
    matched_board_ids = set()
    touched = set()
    for i, (tr, s) in enumerate(zip(merge, summaries)):
        m = matches.get(i)
        point = f"SRID=4326;POINT({s['lon']} {s['lat']})"
        tri, est = s["tri"], s["board"]
        board_point = f"SRID=4326;POINT({est[1]} {est[0]})" if est else None
        if m is not None and m.board is not None:
            board_id = cand[m.board]["id"]
            matched_board_ids.add(board_id)
            status = "possible_duplicate" if m.ambiguous else "active"
            db.update("boards", {"id": board_id}, {"status": status})
            res.matched += 1
            res.ambiguous += int(m.ambiguous)
        else:
            board_id = db.insert("boards", {"location": board_point or point, "side": s["side"], "visible": s["visible"]})[0]["id"]
            res.new_boards += int(s["visible"])
        db.insert("sightings", {
            "id": sighting_ids[i], "board_id": board_id, "drive_id": segment["drive_id"],
            "segment_id": segment["id"],
            "seen_at": (seg_start + timedelta(seconds=tr.best.t)).isoformat(),
            "location": point, "heading_deg": s["heading"], "side": s["side"],
            "board_location": board_point, "loc_method": est and est[2],
            "loc_rms_m": tri and tri.rms_m, "loc_dist_m": tri and tri.dist_m,
            "mean_conf": round(tr.mean_conf, 3), "n_frames": len(tr.dets), "box_height": s["box_height"],
            "crop_path": photos[i]["crop"], "frame_paths": photos[i]["frames"], "frames": s["frames"],
            "crop_box": photos[i]["crop_box"],
            "attributes": classified[i][0] if i in classified else None,
            "classified_by": classified[i][1] if i in classified else None,
        })
        if i in classified:
            touched.add(board_id)

    # --- swap: drop the earlier run's sightings (boards left without any delete themselves, SQL
    # trigger) and their photos; only now, so the board's newest sighting is the new one ---
    if old:
        db.delete_where("sightings", {"id": f"in.({','.join(old)})"})
        keep = set(sighting_ids)
        stale = [p for p in db.list_files("photos", f"{prefix}/") if p.split("/")[2] not in keep]
        db.delete_files("photos", stale)

    # --- Decree 1302 flags from each touched board's newest attributes (SQL trigger set them) ---
    for board_id in touched:
        update_flags(db, board_id)

    res.removed = _mark_removed(db, cand, matched_board_ids, gps, segment["drive_id"])
    return res


def _latlon(gps: GpsLog, t: float) -> tuple[float, float]:
    f = gps.at(t)
    return f.lat, f.lon


def _route_points(gps: GpsLog, every_s: float = 2.0) -> list:
    ts = np.arange(gps.t[0], gps.t[-1] + 1e-9, every_s)
    return [(float(np.interp(t, gps.t, gps.lat)), float(np.interp(t, gps.t, gps.lon))) for t in ts]


def _mark_removed(db: Supabase, cand: list, matched: set, gps: GpsLog, drive_id: str) -> int:
    """The newest drive is the truth: a known board the car passed close by, driving the same way
    as when it was last seen, but that this segment didn't see, is marked 'removed' and leaves
    the public map. It stays a matching candidate, so if a later drive sees it again (it was only
    hidden behind a truck) matching sets it back to 'active'. Only boards last seen on an earlier
    drive count: one from this drive was seen in a neighbouring segment, so the car is passing it
    right now, not missing it. Positions compared are car positions (newest sighting)."""
    n = 0
    for c in cand:
        if c["id"] in matched or c["status"] == "removed" or c["heading_deg"] is None:
            continue
        if c.get("drive_id") == drive_id:
            continue
        d = haversine_m(gps.lat, gps.lon, c["lat"], c["lon"])
        k = int(np.argmin(d))
        if d[k] > REMOVED_RADIUS_M:
            continue
        h = gps.heading_at(float(gps.t[k]))
        if h is not None and matching.angle_diff(h, c["heading_deg"]) <= 45:
            db.update("boards", {"id": c["id"]}, {"status": "removed"})
            n += 1
    return n
