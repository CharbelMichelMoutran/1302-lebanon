"""Detect and track roadside displays through a video segment: one Track per physical display.

YOLO finds boxes in each sampled frame; ByteTrack (via Ultralytics) links boxes across frames
so one board seen in 20 frames becomes one track. ByteTrack sometimes loses a board for a
moment (occlusion by a truck, motion blur) and restarts it under a new ID, so merge_fragments
joins tracks that are clearly the same board continuing.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Optional

import cv2
import numpy as np

# Phones store video sideways or upside down plus a rotation flag. OpenCV ignores the flag,
# so we read it with ffprobe and rotate frames ourselves.
ROTATE = {-90: cv2.ROTATE_90_CLOCKWISE, 270: cv2.ROTATE_90_CLOCKWISE,
          90: cv2.ROTATE_90_COUNTERCLOCKWISE, -270: cv2.ROTATE_90_COUNTERCLOCKWISE,
          180: cv2.ROTATE_180, -180: cv2.ROTATE_180}

# Classes of models/vistas_v2_kaggle/best.pt. store_sign is dropped: shop signs on facades
# are not roadside displays (and the model over-fires on them). The rest = roadside_display.
DROP_CLASSES = {2}


@dataclass
class Det:
    frame: int    # index in the video (not in the sampled sequence)
    t: float      # seconds since the first frame
    box: list     # [x1, y1, x2, y2] in pixels of the upright frame
    conf: float

    @property
    def area(self) -> float:
        return (self.box[2] - self.box[0]) * (self.box[3] - self.box[1])

    @property
    def cx(self) -> float:
        return (self.box[0] + self.box[2]) / 2


@dataclass
class Track:
    id: int
    dets: list = field(default_factory=list)

    @property
    def best(self) -> Det:
        """Largest box = closest, most detailed view."""
        return max(self.dets, key=lambda d: d.area)

    @property
    def mean_conf(self) -> float:
        return float(np.mean([d.conf for d in self.dets]))

    def side(self, frame_w: int) -> str:
        return "left" if self.best.cx < frame_w / 2 else "right"

    def sample(self, n: int = 8) -> list:
        """n detections spread evenly over the track (all of them if shorter)."""
        if len(self.dets) <= n:
            return list(self.dets)
        idx = np.linspace(0, len(self.dets) - 1, n).round().astype(int)
        return [self.dets[i] for i in idx]


def rotation_of(video: Path) -> int:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream_side_data=rotation", "-of", "csv=p=0", str(video)],
                         capture_output=True, text=True).stdout.strip()
    return int(float(out.splitlines()[0])) if out else 0


def frames(video: Path, stride: int = 1, wanted: Optional[set] = None, extra_rot: Optional[int] = None) -> Iterator[tuple]:
    """Yield (frame index, seconds, upright frame) for every stride-th frame, or only the
    frame indices in `wanted`. grab() skips a frame without decoding it, which is cheap.
    extra_rot (a cv2.ROTATE_* code) is applied after the file's own rotation flag: see auto_orient."""
    cap = cv2.VideoCapture(str(video))
    cap.set(cv2.CAP_PROP_ORIENTATION_AUTO, 0)  # we rotate explicitly, never twice
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    file_rot = ROTATE.get(rotation_of(video))

    def rot(frame):
        if file_rot is not None:
            frame = cv2.rotate(frame, file_rot)
        return cv2.rotate(frame, extra_rot) if extra_rot is not None else frame

    last = max(wanted) if wanted else None
    i = 0
    while last is None or i <= last:
        take = (i in wanted) if wanted is not None else (i % stride == 0)
        if not take:
            if not cap.grab():
                break
        else:
            ok, frame = cap.read()
            if not ok:
                break
            # Browser recordings (WebM) have variable frame rate and often no fps header, so
            # take each frame's own timestamp; fall back to index / fps when it is missing.
            ms = cap.get(cv2.CAP_PROP_POS_MSEC)
            t = ms / 1000 if ms > 0 or i == 0 else i / fps
            yield i, t, rot(frame)
        i += 1
    cap.release()


def auto_orient(video: Path, model, imgsz: int = 1280, samples: int = 8) -> Optional[int]:
    """Extra rotation that makes the road upright, or None.

    A phone with rotation lock on records "portrait" video even when held sideways, so the road
    comes out turned 90 degrees (which way depends on how it was held). Only portrait-shaped
    video is checked: we run the detector on a few frames turned each way and keep the
    orientation it is most confident in. The model was trained on upright roads, so it scores
    far higher on the right one. A clear margin is required before rotating anything.
    """
    cap = cv2.VideoCapture(str(video))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 3600
    cap.release()
    wanted = set(np.linspace(n * 0.1, n * 0.9, samples).astype(int).tolist())
    imgs = [f for _, _, f in frames(video, wanted=wanted)]
    if not imgs or imgs[0].shape[0] <= imgs[0].shape[1]:
        return None  # already landscape
    scores = {}
    for code in (None, cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE):
        batch = [cv2.rotate(f, code) if code is not None else f for f in imgs]
        total = 0.0
        for r in model.predict(batch, imgsz=imgsz, conf=0.25, verbose=False):
            total += sum(c for c, k in zip(r.boxes.conf.tolist(), r.boxes.cls.int().tolist()) if k not in DROP_CLASSES)
        scores[code] = total
    best = max(scores, key=scores.get)
    return best if best is not None and scores[best] > 1.3 * scores[None] + 0.5 else None


def run_tracking(video: Path, model, imgsz: int = 1280, conf: float = 0.25, stride: int = 6, extra_rot: Optional[int] = None):
    """Returns (tracks, frame_w, frame_h). stride 6 on 30 fps = 5 fps: enough overlap for the
    tracker to link boxes, six times less compute than every frame."""
    tracks: dict = {}
    w = h = 0
    model.predictor = None  # fresh tracker state per segment
    for i, t, frame in frames(video, stride, extra_rot=extra_rot):
        h, w = frame.shape[:2]
        r = model.track(frame, persist=True, tracker="bytetrack.yaml", imgsz=imgsz, conf=conf, verbose=False)[0]
        if r.boxes.id is None:
            continue
        for box, tid, c, cls in zip(r.boxes.xyxy.tolist(), r.boxes.id.int().tolist(),
                                    r.boxes.conf.tolist(), r.boxes.cls.int().tolist()):
            if cls in DROP_CLASSES:
                continue
            tracks.setdefault(tid, Track(tid)).dets.append(Det(i, t, [round(v, 1) for v in box], round(c, 3)))
    return list(tracks.values()), w, h


def merge_fragments(tracks: list, frame_w: int, max_gap_s: float = 1.5, max_jump: float = 0.15) -> list:
    """Join track B onto track A when B starts within max_gap_s after A ends, they never
    overlap in time, they're on the same side of the frame, and B's first box is close to A's
    last box (centre distance under max_jump x frame width). Same drive only: two boards close
    together are both visible at the same moment, so they overlap in time and never merge."""
    tracks = sorted(tracks, key=lambda tr: tr.dets[0].t)
    merged: list = []
    for tr in tracks:
        target = None
        for prev in reversed(merged):
            a, b = prev.dets[-1], tr.dets[0]
            gap = b.t - a.t
            if gap <= 0 or gap > max_gap_s:
                continue
            ay, by = (a.box[1] + a.box[3]) / 2, (b.box[1] + b.box[3]) / 2
            jump = np.hypot(b.cx - a.cx, by - ay) / frame_w
            if jump <= max_jump and prev.side(frame_w) == tr.side(frame_w):
                target = prev
                break
        if target:
            target.dets.extend(tr.dets)
        else:
            merged.append(tr)
    return merged


def wide_crop(frame: np.ndarray, box: list, pad: float) -> np.ndarray:
    """Box plus `pad` x its own width/height on each side, so the pole or wall around the
    board shows. pad 0 = tight crop."""
    h, w = frame.shape[:2]
    bw, bh = box[2] - box[0], box[3] - box[1]
    x0, y0 = max(0, int(box[0] - pad * bw)), max(0, int(box[1] - pad * bh))
    x1, y1 = min(w, int(box[2] + pad * bw)), min(h, int(box[3] + pad * bh))
    return frame[y0:y1, x0:x1]


def frame_with_box(frame: np.ndarray, box: list, max_w: int = 1280) -> np.ndarray:
    out = frame.copy()
    thick = max(2, frame.shape[1] // 400)
    cv2.rectangle(out, (int(box[0]), int(box[1])), (int(box[2]), int(box[3])), (0, 200, 255), thick)
    if out.shape[1] > max_w:
        s = max_w / out.shape[1]
        out = cv2.resize(out, (max_w, int(out.shape[0] * s)), interpolation=cv2.INTER_AREA)
    return out


def jpeg(img: np.ndarray, quality: int = 82) -> bytes:
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise RuntimeError("JPEG encoding failed")
    return buf.tobytes()
