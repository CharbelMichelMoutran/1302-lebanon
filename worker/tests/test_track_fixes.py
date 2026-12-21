"""Orientation choice, fragment merging and the side-offset fallback."""

import numpy as np
import cv2

from worker.pipeline import track
from worker.pipeline.gps import haversine_m, offset_point
from worker.pipeline.track import Det, Track, merge_fragments


# --- auto_orient: a fake detector whose confidence is the top-left pixel of each image --------

class _Boxes:
    def __init__(self, conf):
        self.conf = _List([conf])
        self.cls = _Cls()


class _List(list):
    def tolist(self):
        return list(self)


class _Cls:
    def int(self):
        return _List([0])


class _Result:
    def __init__(self, img):
        self.boxes = _Boxes(float(img[0, 0]))


class FakeModel:
    def predict(self, batch, **kw):
        return [_Result(img) for img in batch]


def portrait(tl, tr, bl, br):
    """4x2 portrait frame with given corner values. Clockwise puts bl at the top-left,
    counter-clockwise puts tr there, no rotation keeps tl."""
    f = np.zeros((4, 2), np.float32)
    f[0, 0], f[0, 1], f[3, 0], f[3, 1] = tl, tr, bl, br
    return f


def orient(monkeypatch, frame, phone_up):
    monkeypatch.setattr(track, "frames", lambda video, wanted=None, **kw: [(0, 0.0, frame)])
    return track.auto_orient("missing.mp4", FakeModel(), phone_up=phone_up)


def test_sideways_phone_always_turns_even_with_no_boards(monkeypatch):
    # nothing detected anywhere: before the fix this stayed sideways
    assert orient(monkeypatch, portrait(0, 0, 0, 0), "right") in (cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE)


def test_sideways_phone_picks_the_direction_the_detector_prefers(monkeypatch):
    assert orient(monkeypatch, portrait(0, 0.9, 0.1, 0), "left") == cv2.ROTATE_90_COUNTERCLOCKWISE
    assert orient(monkeypatch, portrait(0, 0.1, 0.9, 0), "right") == cv2.ROTATE_90_CLOCKWISE


def test_upright_phone_keeps_portrait_video(monkeypatch):
    assert orient(monkeypatch, portrait(0, 5, 5, 0), "top") is None


def test_no_sensor_needs_a_clear_margin(monkeypatch):
    assert orient(monkeypatch, portrait(1.0, 0, 1.2, 0), None) is None       # 1.2 vs 1.0: too close
    assert orient(monkeypatch, portrait(0.2, 0, 3.0, 0), None) == cv2.ROTATE_90_CLOCKWISE


def test_landscape_video_is_never_turned(monkeypatch):
    assert orient(monkeypatch, np.ones((2, 4), np.float32), "right") is None


# --- merge_fragments ---------------------------------------------------------------------------

W = 1920


def tr(tid, dets):
    t = Track(tid)
    t.dets = [Det(i, tt, box, 0.8) for i, (tt, box) in enumerate(dets)]
    return t


def test_fast_close_board_is_joined():
    # big board near the car: jumps 400 px (21% of the width) across a 0.4 s gap
    a = tr(1, [(0.0, [1200, 300, 1450, 600]), (0.2, [1300, 300, 1550, 600])])
    b = tr(2, [(0.6, [1700, 280, 1920, 620])])
    assert len(merge_fragments([a, b], W)) == 1


def test_two_boards_seen_together_stay_apart():
    a = tr(1, [(0.0, [1200, 300, 1300, 400]), (1.0, [1250, 300, 1350, 400])])
    b = tr(2, [(0.5, [1500, 300, 1600, 400]), (1.5, [1550, 300, 1650, 400])])  # overlaps a in time
    assert len(merge_fragments([a, b], W)) == 2


def test_very_different_sizes_stay_apart():
    a = tr(1, [(0.0, [1200, 300, 1300, 400])])            # 100 px tall
    b = tr(2, [(0.4, [1250, 200, 1450, 600])])            # 400 px tall, right after
    assert len(merge_fragments([a, b], W)) == 2


def test_far_gap_stays_apart():
    a = tr(1, [(0.0, [1200, 300, 1300, 400])])
    b = tr(2, [(3.0, [1210, 300, 1310, 400])])            # 3 s later: another board
    assert len(merge_fragments([a, b], W)) == 2


# --- side offset -------------------------------------------------------------------------------

def test_offset_point_moves_the_right_distance_and_way():
    lat, lon = 33.85, 35.90
    east = offset_point(lat, lon, 90, 5.0)     # heading north, board on the right = east
    assert abs(float(haversine_m(lat, lon, *east)) - 5.0) < 0.05
    assert east[1] > lon and abs(east[0] - lat) < 1e-7
