"""A player's match rating, 1 to 10, the same for both engines.

Where it starts, `ORDINARY`, is also where a player ends up who does what his
position does in an ordinary match (`workload.py`), for as long as he is on
the field. Doing more or less than that moves it. So do kicks at goal and cards,
and a little how the match goes for his side. How good he is on paper never does.
"""

from __future__ import annotations

from typing import Any, Dict

from .match_day import MATCH_MINUTES
from .workload import WORKLOAD, Workload

ORDINARY = 6.5
# What one of each is worth. Put on real matches (62 of the Six Nations), these
# give an average of 6.6, two players in three between 5.7 and 7.5, 8.7 for the
# best on the field, and every position its share of those.
WORTH: Dict[str, float] = {
    "tackles_made": 0.09, "tackles_missed": -0.15, "turnovers_won": 0.45,
    "carries": 0.05, "metres_gained": 0.007, "defenders_beaten": 0.06, "passes": 0.003,
    "knock_ons": -0.15, "penalties_conceded": -0.2, "tries": 0.8,
}
# The same for what no position is expected to do.
BONUS: Dict[str, float] = {
    "conversions": 0.08, "penalty_goals": 0.15, "drop_goals": 0.4, "goal_kicks_missed": -0.15,
    "yellow_cards": -0.7, "red_cards": -1.5,
}
# A match won or lost by `DECIDED_BY` points or more moves everybody by this.
RESULT_COUNTS = 0.6
DECIDED_BY = 20


def _worth(work: Any) -> float:
    return sum(getattr(work, statistic) * worth for statistic, worth in WORTH.items())


_ORDINARY_WORTH = {position: _worth(workload) for position, workload in WORKLOAD.items()}
assert set(WORTH) <= set(Workload._fields)


def match_rating(stats: Any) -> float:
    """`stats` is a `PlayerMatchStats`."""
    expected = _ORDINARY_WORTH.get(stats.position, 0.0) * stats.minutes / MATCH_MINUTES
    bonus = sum(getattr(stats, statistic) * worth for statistic, worth in BONUS.items())
    result = max(-1.0, min(1.0, stats.team_score_diff / DECIDED_BY)) * RESULT_COUNTS
    return max(1.0, min(10.0, ORDINARY + _worth(stats) - expected + bonus + result))
