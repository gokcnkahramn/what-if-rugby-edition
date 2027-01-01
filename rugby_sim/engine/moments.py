"""Which lines of the commentary are the moments of a match."""

from __future__ import annotations

from typing import Optional

_MOMENTS = {
    "conversion": "goal", "penalty_goal": "goal", "drop_goal": "goal",
    "conversion_missed": "missed", "penalty_missed": "missed", "drop_goal_missed": "missed",
    "yellow_card": "yellow_card", "second_yellow_card": "red_card", "red_card": "red_card",
    "injury": "injury", "injury_without_cover": "injury", "break": "break",
    "half_time": "period", "extra_time": "period", "sudden_death": "period", "kicking_competition": "period",
}


def moment_of(kind: str) -> Optional[str]:
    """`kind`: one of `phrases.py`. None for a line like any other."""
    return "try" if kind.startswith("try_") else _MOMENTS.get(kind)
