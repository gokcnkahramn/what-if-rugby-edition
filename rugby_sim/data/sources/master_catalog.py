"""The full player catalog this project knows about: every real union +
every real club + every Hall of Fame Legend + every World Rugby Dream Team
of the Year edition + every nation's squad from every past Rugby World Cup,
Six Nations and Rugby Championship edition we have squads data for + every
supported union's real-but-never-capped ("uncapped") club players + every
union's and every club's own real roster for EVERY season the underlying
dataset covers (2018-2026, not just the current one) - i.e. every squad
selectable anywhere else in this project (Draft mode's historical-
competition picker, Season mode's "widest pool"/specific-year option, ...),
merged into one list. Deliberately NOT deduped by name here (unlike most
other multi-source merges in this project, see `_dedupe_players_by_name`) -
the whole point of pulling every season is that the SAME real player can
and should show up as several distinct "cards", one per season, with that
season's own real form/rating (confirmed with the user: this is the
intended FIFA-style "which year's version of this player" effect, not a
bug to merge away). A single Draft Cup draft still only lets one of a real
player's cards be picked once - see `api_draft_cup.py`'s `_remove_player`,
which excludes every remaining card sharing that player's name the moment
any one of them is picked. Invitational sides (Barbarians, British & Irish
Lions, Pacific Islanders) are already ordinary entries in `POOLS` (see
`national_teams/__init__.py`), so they don't need a separate source here.
(Rugby 08 game data isn't a separate source here either -
`rugby08_dataset.py` only enriches the attributes of players who already
come from one of the sources above, by name match; it never introduces a
player who isn't already in one of those squads.) Not specific to any single mode
- Draft Cup is the first consumer (its random squads draw from the whole
catalog, not a small sample of a couple of unions/clubs), but anything else
that ever wants "any player in our database" (a wider Free pool in
Friendly/Draft mode, a future mode, ...) should call `get_master_catalog()`
too rather than growing its own copy of this logic.

Building it from scratch is slow (~3 minutes measured cold) - real per-
player stat aggregation across ~5900 players, not just a network fetch (the
underlying union/club data is already disk-cached by `rugby_data_client.py`,
but turning that raw cache into `Player` objects is itself the CPU-bound
cost, redone from scratch on every server restart otherwise). So the
already-BUILT catalog is cached to its own disk file (same
`_player_to_dict`/`_player_from_dict` shape `squad_repository.py` already
uses to save/load a drafted squad) - only the very first server start ever
pays the real cost; every restart after that loads this file in well under
a second. `warm_master_catalog_in_background()` is called once at server
startup (`webapp.py`) so it's usually already done by the time any mode's
first request needs it."""

from __future__ import annotations

import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import List, Optional

from ..squad_repository import FORMAT_VERSION, _player_from_dict, _player_to_dict
from ...models import Player
from .rugby_data_client import CACHE_DIR

_lock = threading.Lock()
_CATALOG: Optional[List[Player]] = None
_building = False

_CACHE_PATH = CACHE_DIR / "master_player_catalog.json"

# Bump whenever `_build()` starts pulling from a new source - `FORMAT_VERSION`
# alone only tracks the on-disk Player shape, not which sources fed the
# catalog, so an old disk cache would otherwise look "valid" forever and
# silently miss newly-added sources (e.g. the historical Rugby World Cup
# squads added after the first version of this cache existed).
CATALOG_VERSION = 4


def _load_from_disk() -> Optional[List[Player]]:
    if not _CACHE_PATH.exists():
        return None
    try:
        with open(_CACHE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if data.get("format_version") != FORMAT_VERSION or data.get("catalog_version") != CATALOG_VERSION:
            return None
        return [_player_from_dict(p) for p in data["players"]]
    except Exception:
        return None  # corrupt/stale cache - rebuild from scratch below


def _save_to_disk(players: List[Player]) -> None:
    try:
        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "format_version": FORMAT_VERSION,
            "catalog_version": CATALOG_VERSION,
            "players": [_player_to_dict(p) for p in players],
        }
        with open(_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception:
        pass  # a save failure just means next start rebuilds it - never fatal


#  Real per-season data only goes back this far (see
# `rugby_sim/data/cache/dates_by_season/*.parquet`) - pulling an earlier
# season just honestly falls back to the earliest one that exists (same
# convention `build_union_pool`/`build_club_pool` already document), so
# there's no point requesting years before this one.
EARLIEST_SEASON_YEAR = 2018
LATEST_SEASON_YEAR = 2026


def _build() -> List[Player]:
    from ..clubs import CLUB_POOLS
    from ..dream_team import DREAM_TEAM_SQUADS, get_dream_team_pool
    from ..legends import get_all_legends
    from ..national_teams import POOLS
    from .club_pool_builder import build_club_pool
    from .club_registry import CLUBS_BY_CODE
    from .historical_rugby_championship import (
        AVAILABLE_RUGBY_CHAMPIONSHIP_YEARS,
        get_rugby_championship_year_data,
    )
    from .historical_rwc import AVAILABLE_RWC_YEARS, get_rwc_year_data
    from .historical_six_nations import AVAILABLE_SIX_NATIONS_YEARS, get_six_nations_year_data
    from .pool_builder import ALL_TEAM_IDS, build_union_pool
    from .uncapped_pool import _SUPPORTED_NATION_CODES, build_uncapped_pool

    def _rwc_year_players(year: int) -> List[Player]:
        _pools, squads = get_rwc_year_data(year)
        players: List[Player] = []
        for squad in squads.values():
            players.extend(squad)
        return players

    def _six_nations_year_players(year: int) -> List[Player]:
        squads = get_six_nations_year_data(year)
        players: List[Player] = []
        for squad in squads.values():
            players.extend(squad)
        return players

    def _rugby_championship_year_players(year: int) -> List[Player]:
        squads, _fixtures = get_rugby_championship_year_data(year)
        players: List[Player] = []
        for squad in squads.values():
            players.extend(squad)
        return players

    # Uncapped (real-but-never-capped) club players - selectable in Season
    # mode's own "widest pool" option (see `pool_builder.build_widest_season_pool`)
    # for whichever union a display name is known for - skip the handful of
    # `uncapped_pool`-supported codes (e.g. the Barbarians) this project has
    # no proper display name for, rather than guess one.
    uncapped_codes = [code for code in _SUPPORTED_NATION_CODES if code in ALL_TEAM_IDS]
    season_years = list(range(EARLIEST_SEASON_YEAR, LATEST_SEASON_YEAR + 1))
    union_codes_with_seasons = [code for code in POOLS if code in ALL_TEAM_IDS]
    club_codes_with_seasons = [code for code in CLUB_POOLS if code in CLUBS_BY_CODE]

    jobs = (
        [POOLS[code] for code in POOLS]
        + [CLUB_POOLS[code] for code in CLUB_POOLS]
        + [get_all_legends]
        + [(lambda y=year: get_dream_team_pool(y)) for year in DREAM_TEAM_SQUADS]
        + [(lambda y=year: _rwc_year_players(y)) for year in AVAILABLE_RWC_YEARS]
        + [(lambda y=year: _six_nations_year_players(y)) for year in AVAILABLE_SIX_NATIONS_YEARS]
        + [(lambda y=year: _rugby_championship_year_players(y)) for year in AVAILABLE_RUGBY_CHAMPIONSHIP_YEARS]
        + [
            (lambda c=code: build_uncapped_pool(c, ALL_TEAM_IDS[c][2]))
            for code in uncapped_codes
        ]
        # Every union's and every club's own real roster for every past
        # season the dataset covers, not just the current one - different
        # "cards" of the same real player, one per season, each with that
        # season's own real form (see this module's own docstring).
        + [
            (lambda c=code, y=year: build_union_pool(c, season=str(y)))
            for code in union_codes_with_seasons
            for year in season_years
        ]
        + [
            (lambda c=code, y=year: build_club_pool(c, season=str(y)))
            for code in club_codes_with_seasons
            for year in season_years
        ]
    )

    def _fetch(getter):
        try:
            return getter()
        except Exception:
            return []

    players: List[Player] = []
    with ThreadPoolExecutor(max_workers=min(32, len(jobs))) as pool:
        for result in pool.map(_fetch, jobs):
            players.extend(result)
    return players


def get_master_catalog() -> List[Player]:
    """Returns the full player catalog, building (and disk-caching) it the
    first time anyone actually needs it. Every `Player` returned here is
    the SAME shared object across callers/requests - a caller that wants to
    hand some of them to the web UI must still `_register` them (see
    `webapp_state.py`) the same as any other pool, but must never mutate
    them."""
    global _CATALOG
    if _CATALOG is not None:
        return _CATALOG
    with _lock:
        if _CATALOG is None:
            pool = _load_from_disk()
            if pool is None:
                pool = _build()
                _save_to_disk(pool)
            _CATALOG = pool
    return _CATALOG


def is_master_catalog_ready() -> bool:
    return _CATALOG is not None


def warm_master_catalog_in_background() -> None:
    """Kicks off building the catalog on a background thread - call once,
    at server startup. Skipped under pytest (where `pytest` is already in
    `sys.modules` by the time this would be called) and via an explicit
    opt-out env var - a 3-minute real-data build has no business running
    during a test collection/import, or a throwaway manual script that's
    about to stub out the catalog itself anyway."""
    global _building
    if "pytest" in sys.modules or os.environ.get("RUGBY_SIM_SKIP_MASTER_CATALOG_WARM"):
        return
    if _building or _CATALOG is not None:
        return
    _building = True

    def _run():
        try:
            get_master_catalog()
        except Exception:
            pass  # best-effort warm-up - a real request will just build it (and retry) itself

    threading.Thread(target=_run, daemon=True).start()
