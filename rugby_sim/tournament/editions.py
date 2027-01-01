"""Every competition that can be played, with every year of it."""

from __future__ import annotations

from functools import lru_cache
from typing import Callable, Dict, List

from ..data.sources.club_registry import LEAGUE_DISPLAY_NAMES
from ..data.sources.historical_rugby_championship import AVAILABLE_RUGBY_CHAMPIONSHIP_YEARS
from ..data.sources.historical_rwc import AVAILABLE_RWC_YEARS
from ..data.sources.historical_six_nations import AVAILABLE_SIX_NATIONS_YEARS
from .club_fixtures import load_real_club_fixtures
from .named_tournaments import TOURNAMENTS
from .real_fixtures import RealFixture, load_real_fixtures

SEASONS = ("2022", "2023", "2024", "2025", "2026")
# Its fixtures are known although nobody has played yet.
ANNOUNCED = {"six_nations": ("2027",)}
# Single matches without a table and a winner.
NO_COMPETITION = ("autumn_nations_series", "international_test_matches")
# Years before the fixture lists of today, replayed with the squads of then.
PAST = {
    "six_nations": ("historical_six_nations", AVAILABLE_SIX_NATIONS_YEARS),
    "rugby_championship": ("historical_rugby_championship", AVAILABLE_RUGBY_CHAMPIONSHIP_YEARS),
}


def is_complete(fixtures: List[RealFixture]) -> bool:
    """Not if there are none, and not if the season has only just begun."""
    teams = {name for fixture in fixtures for name in (fixture.home, fixture.away)}
    return bool(fixtures) and len(fixtures) >= len(teams)


@lru_cache(maxsize=None)
def editions() -> List[dict]:
    """[{code, name, kind: "nation" | "club", editions: [{year, setup}, ...]}, ...], the
    latest year first. Reads every fixture list there is, so it takes a second."""
    nations = [
        _listed(key, tournament.name, "nation", _real("key", key, "real", load_real_fixtures) | _past(key))
        for key, tournament in TOURNAMENTS.items() if key not in NO_COMPETITION
    ]
    clubs = [
        _listed(league, name, "club", _real("league", league, "real_club", load_real_club_fixtures))
        for league, name in LEAGUE_DISPLAY_NAMES.items()
    ]
    world_cups = {str(year): {"type": "historical_world_cup", "year": year} for year in AVAILABLE_RWC_YEARS}
    world_cup = _listed("world_cup", "Rugby World Cup", "nation", {**world_cups, "2027": {"type": "world_cup_2027"}})
    return [competition for competition in (world_cup, *nations, *clubs) if competition["editions"]]


def _listed(code: str, name: str, kind: str, setups: Dict[str, dict]) -> dict:
    return {"code": code, "name": name, "kind": kind,
            "editions": [{"year": year, "setup": setups[year]} for year in sorted(setups, reverse=True)]}


def _real(field: str, code: str, kind: str, load: Callable[[str, str], List[RealFixture]]) -> Dict[str, dict]:
    return {season: {"type": kind, field: code, "season": season}
            for season in SEASONS + ANNOUNCED.get(code, ()) if is_complete(load(code, season))}


def _past(key: str) -> Dict[str, dict]:
    kind, years = PAST.get(key, (None, ()))
    return {str(year): {"type": kind, "year": year} for year in years if str(year) not in SEASONS}
