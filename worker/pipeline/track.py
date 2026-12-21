"""Detect and track roadside displays through a video segment: one Track per physical display.

YOLO finds boxes in each sampled frame; ByteTrack (via Ultralytics) links boxes across frames
so one board seen in 20 frames becomes one track. ByteTrack sometimes loses a board for a
moment (occlusion by a truck, motion blur) and restarts it under a new ID, so merge_fragments
joins tracks that are clearly the same board continuing.
"""

from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator, Optional

import cv2
import numpy as np

log = logging.getLogger(__name__)

# Phones store video sideways or upside down plus a rotation flag. OpenCV ignores the flag,
# so we read it with ffprobe and rotate frames ourselves.
ROTATE = {-90: cv2.ROTATE_90_CLOCKWISE, 270: cv2.ROTATE_90_CLOCKWISE,
          90: cv2.ROTATE_90_COUNTERCLOCKWISE, -270: cv2.ROTATE_90_COUNTERCLOCKWISE,
          180: cv2.ROTATE_180, -180: cv2.ROTATE_180}

TRACKER = str(Path(__file__).with_name("bytetrack_long.yaml"))  # 30 s memory, see the file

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


def auto_orient(video: Path, model, imgsz: int = 1280, samples: int = 12, phone_up: Optional[str] = None) -> Optional[int]:
    """Extra rotation that makes the road upright, or None.

    A phone with rotation lock on records "portrait" video even when held sideways, so the road
    comes out turned 90 degrees (which way depends on how it was held). Only portrait-shaped
    video needs this. phone_up is the phone edge that pointed up while recording, from the
    recorder's gravity sensor ("left"/"right" = held sideways, "top" = held upright):
      - sideways: the video MUST be turned; the detector only picks clockwise vs counter-clockwise
        (it was trained on upright roads, so it scores far higher on the upright one, and an
        upside-down road scores near zero). Leaving it as is is not an option, which was the bug:
        on frames with few boards no option cleared the margin and the segment stayed sideways.
      - upright: really a portrait video, keep it.
      - unknown (old recordings, no sensor): compare all three, with a margin before rotating.
    """
    cap = cv2.VideoCapture(str(video))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 3600
    cap.release()
    wanted = set(np.linspace(n * 0.05, n * 0.95, samples).astype(int).tolist())
    imgs = [f for _, _, f in frames(video, wanted=wanted)]
    if not imgs or imgs[0].shape[0] <= imgs[0].shape[1]:
        return None  # already landscape
    if phone_up == "top":
        return None

    def score(code):
        batch = [cv2.rotate(f, code) if code is not None else f for f in imgs]
        return sum(c for r in model.predict(batch, imgsz=imgsz, conf=0.15, verbose=False)
                   for c, k in zip(r.boxes.conf.tolist(), r.boxes.cls.int().tolist()) if k not in DROP_CLASSES)

    cw, ccw = score(cv2.ROTATE_90_CLOCKWISE), score(cv2.ROTATE_90_COUNTERCLOCKWISE)
    turn = cv2.ROTATE_90_CLOCKWISE if cw >= ccw else cv2.ROTATE_90_COUNTERCLOCKWISE
    if phone_up in ("left", "right"):
        log.info("orient: phone sideways (%s up), cw %.1f vs ccw %.1f", phone_up, cw, ccw)
        return turn
    keep = score(None)
    log.info("orient: no sensor, keep %.1f, cw %.1f, ccw %.1f", keep, cw, ccw)
    return turn if max(cw, ccw) > 1.15 * keep + 0.5 else None


def run_tracking(video: Path, model, imgsz: int = 1280, conf: float = 0.25, stride: int = 6, extra_rot: Optional[int] = None,
                 moved: Optional[Callable[[float, float], float]] = None, min_move_m: float = 0.5,
                 stopped_every_s: float = 2.0):
    """Returns (tracks, frame_w, frame_h). stride 6 on 30 fps = 5 fps: enough overlap for the
    tracker to link boxes, six times less compute than every frame.

    With moved (metres the car travelled between two times, from GPS), a frame is only used if
    the car moved at least min_move_m since the last frame used, or stopped_every_s passed (so
    boards seen only while stopped still collect enough detections). Stopped in traffic, a minute of
    near-identical frames adds nothing (every board was already seen on the approach) and made
    the detector flicker between neighbouring signs, which tangled ByteTrack's IDs: 25 boards for
    a handful of shop signs on the first clean drive. Sampling by distance, not time, avoids it."""
    tracks: dict = {}
    w = h = 0
    last_t: Optional[float] = None
    model.predictor = None  # fresh tracker state per segment
    for i, t, frame in frames(video, stride, extra_rot=extra_rot):
        if (moved is not None and last_t is not None and t - last_t < stopped_every_s
                and moved(last_t, t) < min_move_m):
            continue
        last_t = t
        h, w = frame.shape[:2]
        r = model.track(frame, persist=True, tracker=TRACKER, imgsz=imgsz, conf=conf, verbose=False)[0]
        if r.boxes.id is None:
            continue
        for box, tid, c, cls in zip(r.boxes.xyxy.tolist(), r.boxes.id.int().tolist(),
                                    r.boxes.conf.tolist(), r.boxes.cls.int().tolist()):
            if cls in DROP_CLASSES:
                continue
            tracks.setdefault(tid, Track(tid)).dets.append(Det(i, t, [round(v, 1) for v in box], round(c, 3)))
    return list(tracks.values()), w, h


def iou(a: list, b: list) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


STOPPED_M = 4.0  # car moved less than this between two tracks: the scene is still, boxes are comparable


def merge_fragments(tracks: list, frame_w: int, max_gap_s: float = 2.5, max_jump: float = 0.15,
                    moved: Optional[Callable[[float, float], float]] = None) -> list:
    """Join tracks that are the same board. ByteTrack splits one board into several tracks in
    three ways, each handled here:

    1. Two IDs on the same board at the same time: their boxes overlap (IoU > 0.5) in most of
       the frames they share.
    2. A short loss while driving (a truck passes in front): B starts within max_gap_s after A
       ends, same side, similar box size, and B's first box is near where A's last box was.
       "Near" grows with the box and the gap: a board close to the car is big and moves fast
       across the frame (at 5 fps it can jump more than 15% of the width between two frames).
    3. A re-ID while stopped in traffic, after any gap: moved(t1, t2) (metres the car travelled,
       from GPS) is under STOPPED_M and A's last box overlaps B's first box (IoU > 0.3). With the
       car still, a board stays where it was in the frame.

    Two different boards close together are visible at the same moment with boxes side by side
    (low IoU), so they never merge."""
    tracks = sorted(tracks, key=lambda tr: tr.dets[0].t)

    # 1. same board, two IDs at once
    groups: list = []
    for tr in tracks:
        by_frame = {d.frame: d for d in tr.dets}
        for g in groups:
            shared = [(by_frame[d.frame], d) for d in g.dets if d.frame in by_frame]
            if len(shared) >= 2 and sum(iou(a.box, b.box) > 0.5 for a, b in shared) >= 0.6 * len(shared):
                g.dets = _combine(g.dets, tr.dets)
                break
        else:
            groups.append(tr)

    # 2 + 3. one board continuing after a gap
    groups.sort(key=lambda tr: tr.dets[0].t)
    merged: list = []
    for tr in groups:
        target = None
        for prev in reversed(merged):
            a, b = prev.dets[-1], tr.dets[0]
            gap = b.t - a.t
            if gap <= 0 or prev.side(frame_w) != tr.side(frame_w):
                continue
            if moved is not None and moved(a.t, b.t) < STOPPED_M and iou(a.box, b.box) > 0.3:
                target = prev
                break
            if gap > max_gap_s:
                continue
            ha, hb = a.box[3] - a.box[1], b.box[3] - b.box[1]
            if not (0.4 <= hb / max(ha, 1e-6) <= 2.5):
                continue
            wa = max(a.box[2] - a.box[0], b.box[2] - b.box[0])
            ay, by = (a.box[1] + a.box[3]) / 2, (b.box[1] + b.box[3]) / 2
            jump = np.hypot(b.cx - a.cx, by - ay)
            if jump <= max(max_jump * frame_w, 2 * wa) * max(1.0, gap / 0.4):
                target = prev
                break
        if target:
            target.dets = _combine(target.dets, tr.dets)
        else:
            merged.append(tr)
    return merged


def _combine(a: list, b: list) -> list:
    """Detections of two tracks of the same board, in time order, one per frame (most confident)."""
    best: dict = {}
    for d in a + b:
        if d.frame not in best or d.conf > best[d.frame].conf:
            best[d.frame] = d
    return sorted(best.values(), key=lambda d: d.t)


def wide_crop_window(frame_shape: tuple, box: list, pad: float) -> tuple[int, int, int, int]:
    """Pixel window (x0, y0, x1, y1) of the wide crop: box plus `pad` x its own width/height on
    each side, clipped to the frame."""
    h, w = frame_shape[:2]
    bw, bh = box[2] - box[0], box[3] - box[1]
    return (max(0, int(box[0] - pad * bw)), max(0, int(box[1] - pad * bh)),
            min(w, int(box[2] + pad * bw)), min(h, int(box[3] + pad * bh)))


def wide_crop(frame: np.ndarray, box: list, pad: float) -> np.ndarray:
    """Box plus surroundings, so the pole or wall around the board shows. pad 0 = tight crop."""
    x0, y0, x1, y1 = wide_crop_window(frame.shape, box, pad)
    return frame[y0:y1, x0:x1]


def box_in_crop(frame_shape: tuple, box: list, pad: float) -> list[float]:
    """The detection box inside its wide crop, as fractions [x1, y1, x2, y2] of the crop size.
    Stored so the map can draw the box over the photo (and toggle it) without baking it in."""
    x0, y0, x1, y1 = wide_crop_window(frame_shape, box, pad)
    cw, ch = x1 - x0, y1 - y0
    return [round((box[0] - x0) / cw, 4), round((box[1] - y0) / ch, 4),
            round((box[2] - x0) / cw, 4), round((box[3] - y0) / ch, 4)]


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
