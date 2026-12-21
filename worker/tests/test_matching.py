"""Matching across drives: the dense-street cases that broke nearest-neighbour."""

from worker.pipeline.matching import Obs, match

LAT, LON = 33.9, 35.5
M_LAT = 1 / 111_320           # degrees per metre north
M_LON = 1 / (111_320 * 0.83)  # degrees per metre east at 33.9 N (cos 33.9 = 0.83)


def at(east_m, north_m=0.0, side="right", heading=90.0, box_height=0.2):
    return Obs(LAT + north_m * M_LAT, LON + east_m * M_LON, side, heading, box_height)


def test_no_existing_boards_means_all_new():
    assert [m.board for m in match([at(0), at(30)], [])] == [None, None]


def test_far_track_becomes_new_board():
    assert match([at(50)], [at(0)])[0].board is None


def test_three_boards_with_shared_gps_shift():
    # boards 10 m apart (closer than the 12 m radius); the new drive's GPS is 8 m off eastward.
    # Nearest-neighbour would send track 1 (at 18 m) to board 2 (at 20 m) and lose the order.
    boards = [at(0), at(10), at(20)]
    news = [at(8), at(18), at(28)]
    assert [m.board for m in match(news, boards)] == [0, 1, 2]


def test_one_to_one_never_double_assigns():
    ms = match([at(1), at(2)], [at(0)])
    assert sorted(m.board for m in ms if m.board is not None) == [0]
    assert sum(m.board is None for m in ms) == 1


def test_side_of_road_separates_facing_boards():
    # two boards on opposite sides at the same GPS spot
    boards = [at(0, side="left"), at(0, side="right")]
    assert match([at(1, side="right")], boards)[0].board == 1


def test_opposite_direction_flips_side():
    # board seen on the right driving east = on the left driving west
    boards = [at(0, side="right", heading=90), at(3, side="left", heading=90)]
    assert match([at(1, side="left", heading=270)], boards)[0].board == 0


def test_box_height_separates_high_banner_from_low_poster():
    boards = [at(0, box_height=0.05), at(2, box_height=0.35)]
    assert match([at(1, box_height=0.33)], boards)[0].board == 1


def test_close_call_is_flagged_ambiguous():
    boards = [at(0), at(1)]
    m = match([at(0.5)], boards)[0]
    assert m.board is not None and m.ambiguous


# --- photo tiebreak for close calls ---
from worker.pipeline.matching import MAX_COST, Match, resolve_close_calls  # noqa: E402


def _ask(answers):
    calls = []

    def ask(i, j):
        calls.append((i, j))
        return answers.get((i, j), "unsure")
    return ask, calls


def test_clear_matches_are_never_asked():
    ask, calls = _ask({})
    m = {0: Match(3, 0.2, False, 4, 1.4), 1: Match(None, 9.0, False, 5, 9.0)}
    assert resolve_close_calls(m, ask) == m and calls == []


def test_ambiguous_yes_keeps_match():
    ask, _ = _ask({(0, 3): "yes"})
    out = resolve_close_calls({0: Match(3, 0.5, True, 4, 0.6)}, ask)
    assert out[0].board == 3 and not out[0].ambiguous


def test_ambiguous_no_switches_to_runner_up():
    ask, _ = _ask({(0, 3): "no", (0, 4): "yes"})
    out = resolve_close_calls({0: Match(3, 0.5, True, 4, 0.6)}, ask)
    assert out[0].board == 4


def test_ambiguous_no_and_runner_up_no_makes_new_board():
    ask, _ = _ask({(0, 3): "no", (0, 4): "no"})
    assert resolve_close_calls({0: Match(3, 0.5, True, 4, 0.6)}, ask)[0].board is None


def test_unsure_stays_ambiguous():
    ask, _ = _ask({})
    out = resolve_close_calls({0: Match(3, 0.5, True, 4, 0.6)}, ask)
    assert out[0].board == 3 and out[0].ambiguous


def test_near_miss_merged_when_same():
    ask, _ = _ask({(0, 7): "yes"})
    out = resolve_close_calls({0: Match(None, MAX_COST + 0.5, False, 7, MAX_COST + 0.5)}, ask)
    assert out[0].board == 7


def test_near_miss_never_steals_a_taken_board():
    ask, calls = _ask({(1, 7): "yes"})
    m = {0: Match(7, 0.3, False), 1: Match(None, MAX_COST + 0.5, False, 7, MAX_COST + 0.5)}
    assert resolve_close_calls(m, ask)[1].board is None and calls == []
