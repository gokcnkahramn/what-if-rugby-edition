"""The user's own squad in a competition, player by player, for the browser."""

from __future__ import annotations

from typing import List, Optional

from .engine.results import MatchResult
from .models import Player, Position
from .tournament.availability import TournamentAvailability
from .tournament.report import TournamentReport
from .tournament.tournament_stats import PlayerTournamentStats, aggregate_player_stats
from .webapp_state import _player_json, _register

_ORDER = {position: number for number, position in enumerate(Position)}


def squad_json(team: str, squad: List[Player], availability: TournamentAvailability, results: List[MatchResult],
               date: Optional[str] = None) -> List[dict]:
    """By position. `condition`: at the kick-off of the next match, on `date` if anybody knows
    it. `out`: how many matches he misses, None if he can play. The rest is what he has done in
    `results`."""
    _register(squad)
    done = aggregate_player_stats(TournamentReport(name="", results=results))
    condition = availability.starting_condition(team, squad, date)
    out = {id(player): {"matches": matches, "reason": reason} for player, matches, reason in availability.absences(team, squad)}
    return [
        {**_player_json(player), "condition": round(condition.get(id(player), 100.0), 1), "out": out.get(id(player)),
         **_so_far(done.get((team, player.key)))}
        for player in sorted(squad, key=lambda player: (_ORDER[player.natural_position], -player.best_rating))
    ]


def _so_far(stats: Optional[PlayerTournamentStats]) -> dict:
    """What nobody has seen him do is nothing."""
    if stats is None:
        return {"matches": 0, "started": 0, "minutes": 0, "tries": 0, "points": 0, "rating": None}
    return {"matches": stats.matches_rated, "started": stats.matches_started, "minutes": round(stats.minutes),
            "tries": stats.tries, "points": stats.points, "rating": stats.average_rating10}
