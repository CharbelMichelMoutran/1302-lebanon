"""Match a segment's new tracks to boards already in the database (cross-drive deduplication).

Nearest-board-within-12-m fails on dense streets: banners on consecutive lampposts sit
25-40 m apart and two or three boards often fall inside one GPS error circle. So instead:

1. The radius only selects candidates.
2. All new tracks are matched to all candidate boards at once, one-to-one (Hungarian
   algorithm, scipy.optimize.linear_sum_assignment), minimising total cost. A known board can
   take at most one track per segment, so two tracks can't both grab the nearest board.
3. Cost combines distance, side of the road and box height in the frame. Side and height
   are compared only when both drives travelled the same way: driving the other direction
   swaps left/right and shows the other face.
4. Phone GPS error is mostly a shift shared by the whole segment (same satellites, same
   minute). After a first assignment we estimate that shift as the median offset of the
   matched pairs, remove it, and assign again. This keeps order and spacing along the road.
5. A match whose cost is close to the second-best option is flagged ambiguous for review.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import numpy as np
from scipy.optimize import linear_sum_assignment

RADIUS_M = 12.0       # candidate radius; below the 25-40 m spacing of lamppost banners
MAX_COST = 1.5        # above this the track becomes a new board
AMBIGUOUS_MARGIN = 0.25
SIDE_PENALTY = 1.0
HEIGHT_WEIGHT = 2.0   # per unit of (box height / frame height) difference
BIG = 1e6


@dataclass
class Obs:
    """A new track (or an existing board, via its newest sighting) in the matcher's terms."""
    lat: float
    lon: float
    side: Optional[str] = None        # 'left' / 'right' of the car
    heading: Optional[float] = None   # travel direction, degrees
    box_height: Optional[float] = None


@dataclass
class Match:
    board: Optional[int]   # index into boards, None = new board
    cost: float
    ambiguous: bool
    # next-best board (runner-up for a match, nearest for a new board) and its cost: a close call
    # the vision model can settle by comparing photos (process.py, tiebreak)
    alt: Optional[int] = None
    alt_cost: float = BIG


def to_xy(lat, lon, lat0, lon0):
    """Local flat projection in metres around (lat0, lon0); fine over a few km."""
    x = np.radians(np.asarray(lon) - lon0) * 6_371_000.0 * math.cos(math.radians(lat0))
    y = np.radians(np.asarray(lat) - lat0) * 6_371_000.0
    return x, y


def angle_diff(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


def pair_cost(new: Obs, board: Obs, dist: float) -> float:
    if dist > RADIUS_M:
        return BIG
    cost = dist / RADIUS_M
    if new.heading is not None and board.heading is not None:
        same_way = angle_diff(new.heading, board.heading) <= 90
        if new.side and board.side:
            expected = board.side if same_way else ("left" if board.side == "right" else "right")
            if new.side != expected:
                cost += SIDE_PENALTY
        if same_way and new.box_height is not None and board.box_height is not None:
            cost += HEIGHT_WEIGHT * abs(new.box_height - board.box_height)
    elif new.side and board.side and new.side != board.side:
        cost += SIDE_PENALTY * 0.5  # direction unknown: weaker evidence
    return cost


def cost_matrix(news: list[Obs], boards: list[Obs], shift=(0.0, 0.0)) -> np.ndarray:
    lat0 = float(np.mean([o.lat for o in news + boards]))
    lon0 = float(np.mean([o.lon for o in news + boards]))
    nx, ny = to_xy([o.lat for o in news], [o.lon for o in news], lat0, lon0)
    bx, by = to_xy([o.lat for o in boards], [o.lon for o in boards], lat0, lon0)
    nx, ny = nx - shift[0], ny - shift[1]
    d = np.hypot(nx[:, None] - bx[None, :], ny[:, None] - by[None, :])
    return np.array([[pair_cost(n, b, d[i, j]) for j, b in enumerate(boards)] for i, n in enumerate(news)])


def _assign(c: np.ndarray) -> dict[int, int]:
    rows, cols = linear_sum_assignment(c)
    return {int(i): int(j) for i, j in zip(rows, cols) if c[i, j] <= MAX_COST}


def estimate_shift(news: list[Obs], boards: list[Obs], pairs: dict[int, int]) -> tuple[float, float]:
    """Median offset (metres) of new tracks from their matched boards; (0, 0) if under 2 pairs."""
    if len(pairs) < 2:
        return 0.0, 0.0
    lat0, lon0 = news[0].lat, news[0].lon
    nx, ny = to_xy([news[i].lat for i in pairs], [news[i].lon for i in pairs], lat0, lon0)
    bx, by = to_xy([boards[j].lat for j in pairs.values()], [boards[j].lon for j in pairs.values()], lat0, lon0)
    return float(np.median(nx - bx)), float(np.median(ny - by))


def match(news: list[Obs], boards: list[Obs]) -> list[Match]:
    if not news:
        return []
    if not boards:
        return [Match(None, float("inf"), False) for _ in news]

    pairs = _assign(cost_matrix(news, boards))
    shift = estimate_shift(news, boards, pairs)
    c = cost_matrix(news, boards, shift)
    pairs = _assign(c)

    out = []
    for i in range(len(news)):
        if i not in pairs:
            k = int(np.argmin(c[i]))
            out.append(Match(None, float(c[i, k]), False, k, float(c[i, k])))
            continue
        j = pairs[i]
        row = c[i].copy()
        row[j] = np.inf
        k = int(np.argmin(row)) if row.size > 1 else None
        second = float(row[k]) if k is not None else BIG
        out.append(Match(j, float(c[i, j]), second - c[i, j] < AMBIGUOUS_MARGIN, k, second))
    return out


NEAR_MISS = 1.0  # unmatched, but the nearest board costs at most MAX_COST + this: worth a photo check


def resolve_close_calls(matches: dict[int, Match], ask) -> dict[int, Match]:
    """Settle close calls by comparing photos. ask(i, j) -> "yes" | "no" | "unsure" (or None on
    error) answers "is new track i the same structure as board j?"; only close calls are asked.

    - ambiguous match: yes -> keep it (no longer ambiguous); no -> try the runner-up, else new
      board; unsure -> keep it flagged ambiguous (a human reviews).
    - near miss (new board, but a board just over the cost limit): yes -> match it. This catches
      duplicates caused by GPS error.
    Stays one-to-one: a board already taken by another track is never offered again.
    """
    out = dict(matches)
    used = {m.board for m in matches.values() if m.board is not None}
    for i, m in matches.items():
        if m.board is not None and m.ambiguous:
            answer = ask(i, m.board)
            if answer == "yes":
                out[i] = Match(m.board, m.cost, False, m.alt, m.alt_cost)
            elif answer == "no":
                used.discard(m.board)
                if m.alt is not None and m.alt_cost <= MAX_COST and m.alt not in used and ask(i, m.alt) == "yes":
                    out[i] = Match(m.alt, m.alt_cost, False)
                    used.add(m.alt)
                else:
                    out[i] = Match(None, m.cost, False)
        elif (m.board is None and m.alt is not None and m.alt_cost <= MAX_COST + NEAR_MISS
              and m.alt not in used and ask(i, m.alt) == "yes"):
            out[i] = Match(m.alt, m.alt_cost, False)
            used.add(m.alt)
    return out
