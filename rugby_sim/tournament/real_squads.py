"""Who really played for a country or a club in a year."""

from __future__ import annotations

from typing import List

from ..data.clubs import CLUB_POOLS
from ..data.national_teams import POOLS
from ..data.sources.club_registry import CLUBS_BY_CODE
from ..data.sources.pool_builder import build_season_pool
from ..data.sources.union_registry import ALL_TEAM_IDS, NATION_TO_CODE
from ..models.player import Player


def club_squad_for_team(name: str, year: int) -> List[Player]:
    """Nobody for a name that isn't a club's."""
    code = next((club.code for club in CLUBS_BY_CODE.values() if club.name == name), None)
    return CLUB_POOLS[code](season=str(year)) if code else []


def squad_for_team(name: str, year: int) -> List[Player]:
    """The capped players of a country. A few that only ever come to a World Cup have one
    squad for every year."""
    code = next((code for code, (_id, _name, nation) in ALL_TEAM_IDS.items() if nation == name), None)
    if code:
        return build_season_pool(code, year)
    return POOLS[NATION_TO_CODE[name]](season="2026") if name in NATION_TO_CODE else []
