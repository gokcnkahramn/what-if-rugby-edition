"""The full player catalog: every squad that can be picked anywhere in the
game, in one list. Draft Cup draws its offers from it.

It holds every union and every club in every season since 2018, the legends,
the World Rugby Dream Teams, the squads of the old World Cups, Six Nations and
Rugby Championships, and the club players without a cap. The same person is in
it once per season on purpose, each time as good as in that season; whoever
picks one of them has to drop the others (see `api_draft_cup.py`).
"""

from __future__ import annotations

import threading
from typing import List, Optional

from ...models import Player
from ..clubs import CLUB_POOLS
from ..dream_team import DREAM_TEAM_SQUADS, get_dream_team_pool
from ..legends import get_all_legends
from ..national_teams import POOLS
from .attribute_mapping import UNION_STRENGTH
from .club_pool_builder import build_club_pool
from .historical_rugby_championship import AVAILABLE_RUGBY_CHAMPIONSHIP_YEARS, get_rugby_championship_year_data
from .historical_rwc import AVAILABLE_RWC_YEARS, get_rwc_year_data
from .historical_six_nations import AVAILABLE_SIX_NATIONS_YEARS, get_six_nations_year_data
from .kept_on_disk import kept_on_disk, something_to_try_again, trying_again
from .online import is_shut
from .pool_builder import build_union_pool
from .prepare import Call, in_a_process, prepare, prepare_clubs
from .uncapped_pool import build_uncapped_pool
from .union_registry import ALL_TEAM_IDS

# The dataset has no player data from before 2018.
SEASONS = [str(year) for year in range(2018, 2027)]

_UNIONS: List[Call] = [
    (build_union_pool, (code, season)) for code in POOLS if code in ALL_TEAM_IDS for season in SEASONS]
_UNCAPPED: List[Call] = [
    (build_uncapped_pool, (code, ALL_TEAM_IDS[code][2])) for code in UNION_STRENGTH if code in ALL_TEAM_IDS]
# How one edition is read, the editions, and where the squads are in the result.
_TOURNAMENTS = [
    (get_rwc_year_data, AVAILABLE_RWC_YEARS, lambda draw_and_squads: draw_and_squads[1]),
    (get_six_nations_year_data, AVAILABLE_SIX_NATIONS_YEARS, lambda squads: squads),
    (get_rugby_championship_year_data, AVAILABLE_RUGBY_CHAMPIONSHIP_YEARS, lambda squads_and_fixtures: squads_and_fixtures[0]),
]

_lock = threading.Lock()
_catalog: Optional[List[Player]] = None


def get_master_catalog() -> List[Player]:
    """Everybody gets the same `Player` objects, so never change them."""
    global _catalog
    with _lock:
        if _catalog is None:
            prepare_clubs(SEASONS)
            prepare([_UNIONS, _UNCAPPED] + [[(read, (year,)) for year in years] for read, years, _squads in _TOURNAMENTS])
            _catalog = _everybody()
    return _catalog


def is_master_catalog_ready() -> bool:
    return _catalog is not None


def warm_up_in_background() -> None:
    """For the start of the app. Only the first one after an update has work to do."""
    threading.Thread(target=_warm_up, daemon=True).start()


def _warm_up() -> None:
    """First what the menus offer right away, then everything else. Sources that
    were missing before come last, because nobody waits for them."""
    prepare_clubs(["2026", "2025"])
    get_master_catalog()
    if something_to_try_again() and not is_shut():
        in_a_process(_try_missing_sources_again)


def _try_missing_sources_again() -> None:
    with trying_again():
        _everybody()  # only reads what is complete


@kept_on_disk  # one file is opened much faster than a thousand
def _everybody() -> List[Player]:
    players: List[Player] = []
    for pool in [*POOLS.values(), *CLUB_POOLS.values(), get_all_legends]:
        players += pool()
    for year in DREAM_TEAM_SQUADS:
        players += get_dream_team_pool(year)
    for read, years, squads_in in _TOURNAMENTS:
        for year in years:
            try:
                squads = squads_in(read(year))
            except ValueError:  # an edition without a readable squads page
                continue
            for squad in squads.values():
                players += squad
    for build, arguments in _UNCAPPED + _UNIONS:
        players += build(*arguments)
    for code in CLUB_POOLS:
        for season in SEASONS:
            players += build_club_pool(code, season)
    return players
