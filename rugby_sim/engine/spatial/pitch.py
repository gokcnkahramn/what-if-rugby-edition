"""Where something is, seen from one of the two sides.

"Own metres" is the distance from a side's own try line: 0 there, 50 at halfway,
100 at the line it attacks.
"""

from __future__ import annotations

import math
from typing import Tuple

from .constants import (
    AWAY_TRY_LINE_X, FIELD_X_MAX, FIELD_X_MIN, FIELD_Y_MAX, FIELD_Y_MIN, HOME_TRY_LINE_X, MIDDLE_Y, PITCH_LENGTH_M,
)

Point = Tuple[float, float]

SIDES = ("home", "away")
OTHER = {"home": "away", "away": "home"}
FORWARD = {"home": 1, "away": -1}  # which way a side attacks along x


def ahead(side: str, x: float, metres: float) -> float:
    """So many metres further towards the line that `side` attacks."""
    return x + FORWARD[side] * metres


def gained(side: str, start_x: float, end_x: float) -> float:
    return (end_x - start_x) * FORWARD[side]


def own_metres(side: str, x: float) -> float:
    return x - HOME_TRY_LINE_X if side == "home" else AWAY_TRY_LINE_X - x


def x_at(side: str, metres: float) -> float:
    """The opposite of `own_metres`."""
    return HOME_TRY_LINE_X + metres if side == "home" else AWAY_TRY_LINE_X - metres


def to_go(side: str, x: float) -> float:
    """Metres to the line it attacks, below 0 behind it."""
    return PITCH_LENGTH_M - own_metres(side, x)


def zone_number(side: str, x: float) -> int:
    """Which of the five zones of `rules/zones.py` it is, from its own line on."""
    metres = own_metres(side, x)
    return sum(metres >= start for start in (5, 22, 78, 95))


def in_own_22(side: str, x: float) -> bool:
    return own_metres(side, x) <= 22


def in_touch(y: float) -> bool:
    return y <= 0 or y >= FIELD_Y_MAX


def nearer_touchline(y: float) -> float:
    return 0.0 if y < MIDDLE_Y else FIELD_Y_MAX


def room(y: float, going: int) -> float:
    """Metres to the touchline on that side: `going` is 1 towards higher y."""
    return FIELD_Y_MAX - y if going > 0 else y


def distance(one: Point, other: Point) -> float:
    return math.hypot(one[0] - other[0], one[1] - other[1])


def between(value: float, low: float, high: float) -> float:
    return low if value < low else high if value > high else value


def on_the_field(point: Point) -> Point:
    """The nearest place where a player can stand."""
    return between(point[0], FIELD_X_MIN, FIELD_X_MAX), between(point[1], FIELD_Y_MIN, FIELD_Y_MAX)


def set_piece_mark(point: Point) -> Point:
    """Scrums and penalties are never closer than 5 m to a try line or a
    touchline."""
    return between(point[0], HOME_TRY_LINE_X + 5, AWAY_TRY_LINE_X - 5), between(point[1], 5.0, FIELD_Y_MAX - 5)


def angle_to_posts(side: str, point: Point) -> float:
    """How far to the side a kick at goal is taken: 0 in front of the posts, 90
    from the corner."""
    return math.degrees(math.atan2(abs(point[1] - MIDDLE_Y), max(0.1, to_go(side, point[0]))))
