import json

import pytest

from worker.pipeline.gps import GpsLog, bearing_deg, haversine_m


def log(tmp_path, points):
    p = tmp_path / "gps.json"
    p.write_text(json.dumps({"started_at": "2026-12-10T10:00:00Z", "points": points}))
    return GpsLog.load(p)


def test_haversine_one_degree_latitude():
    assert haversine_m(33.0, 35.0, 34.0, 35.0) == pytest.approx(111_195, rel=1e-3)


def test_bearing_north_and_east():
    assert bearing_deg(33.0, 35.0, 33.1, 35.0) == pytest.approx(0, abs=0.01)
    assert bearing_deg(33.0, 35.0, 33.0, 35.1) == pytest.approx(90, abs=0.1)


def test_interpolates_between_fixes(tmp_path):
    g = log(tmp_path, [{"t": 0, "lat": 33.0, "lon": 35.0}, {"t": 2000, "lat": 33.002, "lon": 35.0}])
    f = g.at(1.0)
    assert f.lat == pytest.approx(33.001)
    assert f.heading == pytest.approx(0, abs=0.01)


def test_clamps_outside_log_and_sorts(tmp_path):
    g = log(tmp_path, [{"t": 1000, "lat": 33.001, "lon": 35.0}, {"t": 0, "lat": 33.0, "lon": 35.0}])
    assert g.at(-5).lat == pytest.approx(33.0)
    assert g.at(99).lat == pytest.approx(33.001)


def test_heading_unknown_when_stopped(tmp_path):
    g = log(tmp_path, [{"t": 0, "lat": 33.0, "lon": 35.0}, {"t": 4000, "lat": 33.00001, "lon": 35.0}])
    assert g.at(2.0).heading is None


def test_single_fix_is_a_standing_car(tmp_path):
    g = log(tmp_path, [{"t": 0, "lat": 33.0, "lon": 35.0}, {"t": 1000, "lat": None, "lon": None}])
    assert g.at(5).lat == pytest.approx(33.0)
    assert g.at(5).heading is None


def test_no_fix_fails(tmp_path):
    with pytest.raises(ValueError):
        log(tmp_path, [{"t": 0, "lat": None, "lon": None}])
