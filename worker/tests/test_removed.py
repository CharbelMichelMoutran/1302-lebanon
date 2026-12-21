"""'Removed': a board missed by a new drive leaves the map. Only boards last seen on an earlier
drive can be marked, never one from the drive being processed (seen in a neighbouring segment)."""

from datetime import datetime, timezone

from worker.pipeline.gps import GpsLog
from worker.pipeline.process import _mark_removed


class FakeDb:
    def __init__(self):
        self.updates = []

    def update(self, table, match, values):
        self.updates.append((match["id"], values["status"]))


def gps_heading_north():
    lats = [33.8500 + i * 0.00005 for i in range(10)]  # ~5.5 m per second, heading north
    return GpsLog(datetime(2026, 12, 19, tzinfo=timezone.utc), list(range(10)), lats, [35.9] * 10, [3] * 10, [0.0] * 10)


def board(id_, drive):
    return {"id": id_, "status": "active", "heading_deg": 0.0, "lat": 33.85025, "lon": 35.9, "drive_id": drive}


def test_board_from_earlier_drive_is_marked():
    db = FakeDb()
    assert _mark_removed(db, [board("a", "old-drive")], set(), gps_heading_north(), "this-drive") == 1
    assert db.updates == [("a", "removed")]


def test_board_from_same_drive_is_not_marked():
    db = FakeDb()
    assert _mark_removed(db, [board("b", "this-drive")], set(), gps_heading_north(), "this-drive") == 0
    assert db.updates == []


def test_matched_board_is_not_marked():
    db = FakeDb()
    assert _mark_removed(db, [board("c", "old-drive")], {"c"}, gps_heading_north(), "this-drive") == 0


def test_duplicate_flagged_board_can_also_be_removed():
    db = FakeDb()
    b = {**board("d", "old-drive"), "status": "possible_duplicate"}
    assert _mark_removed(db, [b], set(), gps_heading_north(), "this-drive") == 1
