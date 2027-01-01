"""What a match asks of every position: averages of real Six Nations matches
(2022-2026) for one shirt over 80 minutes, worked out by
`scripts/real_workload.py`.

The Old Engine shares the work of a match out by them, and both engines judge
a player by them (`match_rating.py`): ten tackles are a quiet day for a
flanker and a busy one for a wing.
"""

from __future__ import annotations

from typing import Dict, NamedTuple

from ...models.position import Position


class Workload(NamedTuple):
    """Named like the fields of `PlayerMatchStats`."""

    tackles_made: float
    tackles_missed: float
    carries: float
    metres_gained: float
    defenders_beaten: float
    passes: float
    kicks: float  # from hand
    knock_ons: float
    penalties_conceded: float
    turnovers_won: float
    tries: float


_PROP = Workload(12.0, 1.4, 7.1, 8.3, 0.6, 2.8, 0.0, 0.3, 1.3, 0.2, 0.08)
_LOCK = Workload(13.3, 1.1, 7.2, 13.8, 0.7, 5.0, 0.0, 0.6, 0.9, 0.3, 0.08)
_FLANKER = Workload(13.2, 1.4, 7.0, 18.1, 0.9, 3.9, 0.1, 0.5, 0.6, 0.45, 0.13)
_CENTRE = Workload(9.4, 2.0, 9.3, 37.9, 2.3, 7.1, 0.9, 0.7, 0.5, 0.3, 0.31)
_WING = Workload(3.8, 1.3, 7.0, 47.7, 2.4, 4.2, 1.8, 0.7, 0.4, 0.15, 0.35)

WORKLOAD: Dict[Position, Workload] = {
    Position.LOOSEHEAD_PROP: _PROP,
    Position.HOOKER: Workload(13.2, 1.5, 8.3, 17.8, 0.8, 3.9, 0.0, 0.3, 0.6, 0.35, 0.25),
    Position.TIGHTHEAD_PROP: _PROP,
    Position.LOCK_1: _LOCK,
    Position.LOCK_2: _LOCK,
    Position.BLINDSIDE_FLANKER: _FLANKER,
    Position.OPENSIDE_FLANKER: _FLANKER,
    Position.NUMBER_8: Workload(12.9, 1.1, 10.9, 30.2, 1.6, 5.1, 0.1, 0.6, 0.7, 0.25, 0.10),
    Position.SCRUM_HALF: Workload(7.4, 1.9, 6.6, 28.4, 1.8, 75.2, 11.7, 0.8, 0.4, 0.1, 0.24),
    Position.FLY_HALF: Workload(8.5, 1.8, 7.4, 32.5, 1.6, 25.1, 8.4, 0.5, 0.3, 0.2, 0.11),
    Position.LEFT_WING: _WING,
    Position.INSIDE_CENTRE: _CENTRE,
    Position.OUTSIDE_CENTRE: _CENTRE,
    Position.RIGHT_WING: _WING,
    Position.FULLBACK: Workload(3.2, 1.0, 8.0, 52.0, 2.1, 6.1, 3.0, 0.7, 0.3, 0.1, 0.25),
}


def whole_side(statistic: str) -> float:
    """What the 15 of a side do together."""
    return sum(getattr(workload, statistic) for workload in WORKLOAD.values())
