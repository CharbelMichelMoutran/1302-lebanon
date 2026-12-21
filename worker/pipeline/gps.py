"""GPS log from the in-browser recorder, and position lookup at any video time.

The recorder writes one JSON file per segment:
    {"started_at": "<ISO time of the first video frame>",
     "points": [{"t": <ms since the first frame>, "lat", "lon", "acc", "heading", "speed"}, ...]}
Phones report about one fix per second; video frames come 30 per second, so we interpolate
linearly between the two fixes around a frame. At 50 km/h the car moves ~14 m between fixes,
so skipping interpolation would put boards up to 14 m off on top of GPS error.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np

EARTH_R = 6_371_000.0


def haversine_m(lat1, lon1, lat2, lon2):
    """Great-circle distance in metres (works on scalars and numpy arrays)."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp, dl = p2 - p1, np.radians(lon2 - lon1)
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * EARTH_R * np.arcsin(np.sqrt(a))


def bearing_deg(lat1, lon1, lat2, lon2) -> float:
    """Initial compass bearing from point 1 to point 2, 0 = north, clockwise."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def offset_point(lat: float, lon: float, bearing: float, dist_m: float) -> tuple[float, float]:
    """The point dist_m from (lat, lon) toward compass bearing (flat approximation, fine for metres)."""
    b = math.radians(bearing)
    dlat = dist_m * math.cos(b) / EARTH_R
    dlon = dist_m * math.sin(b) / (EARTH_R * math.cos(math.radians(lat)))
    return lat + math.degrees(dlat), lon + math.degrees(dlon)


@dataclass
class Fix:
    lat: float
    lon: float
    acc: Optional[float]      # metres, as reported by the phone
    heading: Optional[float]  # degrees, 0 = north; None when standing still


class GpsLog:
    def __init__(self, started_at: datetime, t_s, lat, lon, acc, heading, phone_up: Optional[str] = None):
        order = np.argsort(t_s)
        self.started_at = started_at
        self.t = np.asarray(t_s, float)[order]
        self.lat = np.asarray(lat, float)[order]
        self.lon = np.asarray(lon, float)[order]
        self.acc = np.asarray(acc, float)[order]
        self.heading = np.asarray(heading, float)[order]  # NaN where the phone gave none
        self.phone_up = phone_up  # phone edge pointing up while recording (recorder's gravity sensor)

    @classmethod
    def load(cls, path: Path) -> "GpsLog":
        d = json.loads(Path(path).read_text())
        pts = [p for p in d["points"] if p.get("lat") is not None and p.get("lon") is not None]
        if not pts:
            raise ValueError(f"{path}: no GPS fixes")
        if len(pts) == 1:  # very short clip: treat the car as standing at that one fix
            pts = [pts[0], {**pts[0], "t": pts[0]["t"] + 1000}]
        nan = float("nan")
        return cls(
            datetime.fromisoformat(d["started_at"].replace("Z", "+00:00")),
            [p["t"] / 1000 for p in pts],
            [p["lat"] for p in pts],
            [p["lon"] for p in pts],
            [p["acc"] if p.get("acc") is not None else nan for p in pts],
            [p["heading"] if p.get("heading") is not None else nan for p in pts],
            d.get("phone_up"),
        )

    def at(self, t: float) -> Fix:
        """Interpolated position at t seconds after the first video frame (clamped to the log)."""
        lat = float(np.interp(t, self.t, self.lat))
        lon = float(np.interp(t, self.t, self.lon))
        acc = float(np.interp(t, self.t, self.acc))
        return Fix(lat, lon, None if math.isnan(acc) else acc, self.heading_at(t))

    def heading_at(self, t: float, window_s: float = 2.0, min_move_m: float = 3.0) -> Optional[float]:
        """Travel direction around t, from the positions window_s before and after.

        Computed from movement instead of trusting the phone's own heading field: iPhone Safari
        often reports null, and both platforms report noise when slow. Below min_move_m of
        movement in the window (stopped at a light) the direction is unknown.
        """
        a, b = max(t - window_s, self.t[0]), min(t + window_s, self.t[-1])
        lat1, lon1 = np.interp(a, self.t, self.lat), np.interp(a, self.t, self.lon)
        lat2, lon2 = np.interp(b, self.t, self.lat), np.interp(b, self.t, self.lon)
        if haversine_m(lat1, lon1, lat2, lon2) < min_move_m:
            return None
        return bearing_deg(lat1, lon1, lat2, lon2)
