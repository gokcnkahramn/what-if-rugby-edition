"""What the matches before have left in everybody's legs.

It goes by the minutes somebody has played. A whole match takes about fifteen points of
condition from an ordinary player, more from an unfit one, and a week later half of that is
gone. Who plays every week starts his matches at about 86, after a week off at 93.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Optional

from ..engine.results import MatchResult
from ..engine.rules.match_day import MATCH_MINUTES
from ..models.player import Player

A_WHOLE_MATCH = 18.0
# He has trained alone for weeks: his first match is as hard as the third within a few days.
BACK_FROM_AN_INJURY = 45.0
A_WEEK = 7  # days, also between two matches nobody knows the dates of
# Less than this isn't worth remembering.
_NOTHING = 0.5


@dataclass
class Tiredness:
    """By the name of the team and `Player.key`, like the layoffs in `availability.py`."""

    # team -> player key -> what was in his legs right after the team's last match
    _load: Dict[str, Dict[str, float]] = field(default_factory=dict)
    _last_played: Dict[str, Optional[str]] = field(default_factory=dict)

    def condition(self, team_name: str, player: Player, date: Optional[str] = None) -> float:
        """0 to 100, at the kick-off of a match on `date` (YYYYMMDD)."""
        load = self._load.get(team_name, {}).get(player.key, 0.0) * self._left(team_name, date)
        return 100.0 - load * (1.5 - player.attributes.fitness / 100)

    def add_match(self, result: MatchResult, date: Optional[str] = None) -> None:
        for team in (result.home, result.away):
            left = self._left(team.name, date)
            load = {key: before * left for key, before in self._load.get(team.name, {}).items() if before * left > _NOTHING}
            for played in result.player_stats:
                if played.team == team.name:
                    key = played.player.key
                    load[key] = load.get(key, 0.0) + A_WHOLE_MATCH * played.minutes / MATCH_MINUTES
            self._load[team.name], self._last_played[team.name] = load, date

    def comes_back(self, team_name: str, player_key: str) -> None:
        """After the team's last match his injury is over."""
        load = self._load.setdefault(team_name, {})
        load[player_key] = max(load.get(player_key, 0.0), BACK_FROM_AN_INJURY)

    def _left(self, team_name: str, date: Optional[str]) -> float:
        """The part of it that is still there on `date`."""
        return 0.5 ** (_days_between(self._last_played.get(team_name), date) / A_WEEK)


def _days_between(earlier: Optional[str], later: Optional[str]) -> int:
    """The competitions of a season don't follow each other strictly by date. If the later
    match was really the earlier one, nobody knows, and it counts as a week."""
    if not earlier or not later:
        return A_WEEK
    days = (datetime.strptime(later, "%Y%m%d") - datetime.strptime(earlier, "%Y%m%d")).days
    return days if days > 0 else A_WEEK
