"""How many home-grown players a club names for a match, on average over the season.

The Premiership wants 15 players of 23 who may play for England (EQP), the Top 14 and Pro D2
want 16 who were trained in France (JIFF), 14 in a club's first season there. We only know
nationalities, or else where somebody really plays (`Player.counts_for`). This is worked out
from the matches after they have been played and never has a say in who is picked.

A French club that falls short loses points in the table, as it really does. An English one
loses money, which this game doesn't take away: it is only reported.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Collection, Dict, List, Optional

from ..engine.results import MatchResult
from .standings import Standings

HOME_COUNTRY: Dict[str, str] = {"premiership": "ENG", "top14": "FRA", "pro_d2": "FRA"}
_NEEDED: Dict[str, int] = {"premiership": 15, "top14": 16, "pro_d2": 16}
_NEEDED_BY_NEWCOMERS = 14  # in France
_LOSES_POINTS = ("top14", "pro_d2")


@dataclass
class HomeGrownAverage:
    """Of one club."""

    club: str
    league_key: str
    flag: str
    matches_counted: int
    average: float
    threshold: float
    compliant: bool
    penalty_points: int = 0
    penalty_kind: str = "none"  # "none" | "points_deduction" | "compliance_only"


def home_grown_averages(results: List[MatchResult], league_key: str,
                        newcomers: Collection[str] = ()) -> Dict[str, HomeGrownAverage]:
    """{club: its average} over the matches of a regular season, nothing for a league without
    such a rule. `newcomers`: the clubs in their first season of it."""
    flag = HOME_COUNTRY.get(league_key)
    if flag is None:
        return {}
    named: Dict[str, List[int]] = {}
    for result in results:
        for team in (result.home, result.away):
            named.setdefault(team.name, []).append(sum(p.counts_for in (flag, None) for p in team.lineup.matchday_squad()))
    return {club: _average(club, counts, league_key, flag, club in newcomers) for club, counts in named.items()}


def _average(club: str, counts: List[int], league_key: str, flag: str, is_new: bool) -> HomeGrownAverage:
    needed = _NEEDED_BY_NEWCOMERS if is_new and league_key in _LOSES_POINTS else _NEEDED[league_key]
    average = sum(counts) / len(counts)
    return HomeGrownAverage(club, league_key, flag, len(counts), round(average, 2), needed, compliant=average >= needed)


def take_points_away(averages: Dict[str, HomeGrownAverage], standings: Optional[Standings]) -> None:
    """Two to six points, by how much is missing. Two and six are what the real rule says, the
    steps between them aren't published."""
    for row in averages.values():
        if row.compliant:
            continue
        if row.league_key not in _LOSES_POINTS:
            row.penalty_kind = "compliance_only"
            continue
        row.penalty_kind = "points_deduction"
        row.penalty_points = 2 + round(4 * min(1.0, (row.threshold - row.average) / row.threshold))
        if standings is not None and row.club in standings.rows:
            standings.rows[row.club].penalty_points = row.penalty_points
