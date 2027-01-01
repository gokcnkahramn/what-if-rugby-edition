"""The players of a country in a year, also in one that the data doesn't have yet."""

from __future__ import annotations

from typing import List

from ..data.sources.pool_builder import build_widest_season_pool
from ..data.sources.union_registry import ALL_TEAM_IDS
from ..models.player import Player
from ..tournament.real_squads import squad_for_team
from ..tournament.season_plan import LAST_KNOWN_YEAR
from .ageing import grown_older

_A_WHOLE_SQUAD = 30


def national_squad(name: str, year: int) -> List[Player]:
    """Who has played for it. In later years the best of the others follow those who stop."""
    known = min(year, LAST_KNOWN_YEAR)
    squad = _older(squad_for_team(name, known), known, year)
    code = next((code for code, (_id, _name, nation) in ALL_TEAM_IDS.items() if nation == name), None)
    missing = _A_WHOLE_SQUAD - len(squad)
    if year == known or missing <= 0 or code is None:
        return squad
    there = {player.key for player in squad}
    others = [player for player in everybody_of(code, year) if player.key not in there]
    return squad + sorted(others, key=lambda player: -player.best_rating)[:missing]


def everybody_of(code: str, year: int) -> List[Player]:
    """Also who has never played for it."""
    known = min(year, LAST_KNOWN_YEAR)
    return _older(build_widest_season_pool(code, known), known, year)


def _older(squad: List[Player], was_in: int, year: int) -> List[Player]:
    return [older for player in squad if (older := grown_older(player, was_in, year))]
