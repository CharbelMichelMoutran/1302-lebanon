"""Triangulation on synthetic drives: the car drives north past a board; boxes are where a pinhole
camera with the same field of view would see it."""

import math
import random

from worker.pipeline.triangulate import HFOV_DEG, M_PER_DEG_LAT, M_PER_DEG_LON_EQ, triangulate

LAT0, LON0, W = 33.85, 35.90, 1920
K_LON = M_PER_DEG_LON_EQ * math.cos(math.radians(LAT0))


def frames_for(board_xy, car_ys, car_x=0.0, heading=0.0, gps_noise=0.0, heading_noise=0.0, seed=0):
    """Car at (car_x, y) metres east/north of the origin, heading `heading`; box centred on the board."""
    rnd = random.Random(seed)
    half = math.tan(math.radians(HFOV_DEG) / 2)
    out = []
    for n, y in enumerate(car_ys):
        dx, dy = board_xy[0] - car_x, board_xy[1] - y
        angle = math.degrees(math.atan2(dx, dy)) - heading
        if abs(angle) >= HFOV_DEG / 2:
            continue  # out of frame
        cx = W / 2 + math.tan(math.radians(angle)) / half * (W / 2)
        out.append({
            "lat": LAT0 + (y + rnd.gauss(0, gps_noise)) / M_PER_DEG_LAT,
            "lon": LON0 + (car_x + rnd.gauss(0, gps_noise)) / K_LON,
            "heading": heading + rnd.gauss(0, heading_noise),
            "box": [cx - 20, 400, cx + 20, 500], "t": n * 0.2,
        })
    return out


def err_m(fix, board_xy):
    x = (fix.lon - LON0) * K_LON
    y = (fix.lat - LAT0) * M_PER_DEG_LAT
    return math.hypot(x - board_xy[0], y - board_xy[1])


def test_exact_rays_recover_the_board():
    board = (9.0, 40.0)  # 9 m to the right of the road, 40 m ahead of the start
    fix = triangulate(frames_for(board, [i * 2.0 for i in range(15)]), W)
    assert fix is not None and err_m(fix, board) < 0.1


def test_noisy_rays_stay_within_a_few_metres():
    board = (-7.0, 35.0)  # left side
    fix = triangulate(frames_for(board, [i * 1.5 for i in range(18)], gps_noise=0.5, heading_noise=1.5, seed=3), W)
    assert fix is not None and err_m(fix, board) < 3.0


def test_board_straight_ahead_falls_back():
    # far ahead on the car's own line: rays are parallel, no crossing
    assert triangulate(frames_for((0.0, 200.0), [i * 2.0 for i in range(10)]), W) is None


def test_standing_car_falls_back():
    assert triangulate(frames_for((8.0, 30.0), [0.0] * 10), W) is None


def test_too_few_frames_fall_back():
    assert triangulate(frames_for((8.0, 30.0), [0.0, 5.0, 10.0]), W) is None


def test_missing_headings_borrow_the_nearest_one():
    board = (9.0, 40.0)
    fr = frames_for(board, [i * 2.0 for i in range(15)])
    for f in fr[1::2]:
        f["heading"] = None  # every other frame: car too slow for a GPS heading
    fix = triangulate(fr, W)
    assert fix is not None and fix.n_rays == len(fr) and err_m(fix, board) < 0.1
