"""Location v2: triangulate a board from the bearings of its box across frames.

v1 puts each board at the car's GPS position when its box is largest, so every sign seen in the
same second lands on the same point, 5-15 m from where it really stands. Here, every frame of a
track gives a ray: from the car's position, in the direction of the box centre (car heading +
the box's angle off the image centre, through a pinhole camera of known horizontal field of
view). The board is the point closest to all rays (least squares). As the car drives past, the
rays fan out and cross at the board; a board seen straight ahead the whole time gives nearly
parallel rays and no reliable crossing, so we fall back to v1.

Error sources, largest first: phone yaw (mount not pointing exactly along the car), GPS heading
noise in turns, GPS position noise (2-4 m, mostly a shared offset that moves car and board
together), field-of-view guess. Checks below reject solutions those errors make unstable.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import Optional

import numpy as np

# iPhone main camera in landscape 16:9 video, with stabilisation crop: about 60-65 degrees.
HFOV_DEG = float(os.environ.get("CAMERA_HFOV_DEG", 63))
MIN_RAYS = 4
MIN_BASELINE_M = 5.0      # car must move at least this much while seeing the board
MIN_SPREAD_DEG = 4.0      # rays must fan out at least this much
MIN_DIST_M, MAX_DIST_M = 2.0, 80.0
MAX_RMS_M = 4.0           # rays must pass within this of the solution, on average
HEADING_FILL_S = 5.0      # a frame without heading borrows the nearest one this close in time
M_PER_DEG_LAT = 110_540.0
M_PER_DEG_LON_EQ = 111_320.0


@dataclass
class Fix:
    lat: float
    lon: float
    rms_m: float        # mean distance of the rays from the point (how well they agree)
    n_rays: int
    dist_m: float       # distance from the nearest car position


def box_angle_deg(cx: float, frame_w: int, hfov_deg: float = HFOV_DEG) -> float:
    """Angle of an image column off the optical axis (positive = right), pinhole model."""
    half = math.tan(math.radians(hfov_deg) / 2)
    return math.degrees(math.atan((cx - frame_w / 2) / (frame_w / 2) * half))


def triangulate(frames: list, frame_w: int, hfov_deg: float = HFOV_DEG) -> Optional[Fix]:
    """frames: [{lat, lon, heading, box: [x1, y1, x2, y2]}, ...] for one track. None = no
    trustworthy crossing (too few rays, too little movement, nearly parallel, or inconsistent)."""
    rays = [f for f in _fill_headings(frames) if f.get("heading") is not None and f.get("lat") is not None]
    if len(rays) < MIN_RAYS:
        return None
    lat0 = float(np.mean([f["lat"] for f in rays]))
    lon0 = float(np.mean([f["lon"] for f in rays]))
    k_lon = M_PER_DEG_LON_EQ * math.cos(math.radians(lat0))
    cars = np.array([((f["lon"] - lon0) * k_lon, (f["lat"] - lat0) * M_PER_DEG_LAT) for f in rays])
    bearings = np.array([f["heading"] + box_angle_deg((f["box"][0] + f["box"][2]) / 2, frame_w, hfov_deg) for f in rays])
    dirs = np.stack([np.sin(np.radians(bearings)), np.cos(np.radians(bearings))], axis=1)  # east, north

    baseline = float(np.max(np.linalg.norm(cars - cars[0], axis=1)))
    # spread of ray directions (circular, so 359 vs 1 degrees counts as 2)
    rel = (bearings - bearings[0] + 180) % 360 - 180
    spread = float(rel.max() - rel.min())
    if baseline < MIN_BASELINE_M or spread < MIN_SPREAD_DEG:
        return None

    # point p minimising the summed squared distance to every ray: sum(P_i) p = sum(P_i c_i),
    # with P_i = I - d_i d_i^T projecting onto the ray's normal
    A = np.zeros((2, 2))
    b = np.zeros(2)
    for c, d in zip(cars, dirs):
        P = np.eye(2) - np.outer(d, d)
        A += P
        b += P @ c
    if np.linalg.eigvalsh(A)[0] < 1e-3 * len(rays):  # nearly parallel rays
        return None
    p = np.linalg.solve(A, b)

    ahead = np.einsum("ij,ij->i", p - cars, dirs)  # distance along each ray: must be in front
    if np.mean(ahead > 0) < 0.8:
        return None
    perp = np.linalg.norm((p - cars) - ahead[:, None] * dirs, axis=1)
    rms = float(np.sqrt(np.mean(perp ** 2)))
    dist = float(np.min(np.linalg.norm(cars - p, axis=1)))
    if rms > MAX_RMS_M or not (MIN_DIST_M <= dist <= MAX_DIST_M):
        return None
    return Fix(lat0 + p[1] / M_PER_DEG_LAT, lon0 + p[0] / k_lon, round(rms, 2), len(rays), round(dist, 1))


def _fill_headings(frames: list) -> list:
    """GPS heading is unknown when the car crawls (stuck in traffic), but a crawling car doesn't
    turn: borrow the heading of the nearest frame in time, if it is within HEADING_FILL_S."""
    known = [(f["t"], f["heading"]) for f in frames if f.get("heading") is not None and "t" in f]
    if not known:
        return frames
    out = []
    for f in frames:
        if f.get("heading") is None and "t" in f:
            t, h = min(known, key=lambda k: abs(k[0] - f["t"]))
            if abs(t - f["t"]) <= HEADING_FILL_S:
                f = {**f, "heading": h}
        out.append(f)
    return out
