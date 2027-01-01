"""Every kind of tournament the user can start, in one table.

`setup` is plain data that says which one: `type`, a key of `COMPETITIONS`, and what that
kind needs (`key`, `league`, `season`, `year`, `fixture_mode`, `format`, `pool_count`),
plus an optional `seed`. `editions.py` lists all setups of the real ones. One the user has
made up also has a `title` and the `codes` of its teams (name -> whose crest and shirts).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Union

from ..data.national_teams import POOLS
from ..data.sources.club_registry import LEAGUE_DISPLAY_NAMES
from ..data.sources.historical_rugby_championship import get_rugby_championship_year_data
from ..data.sources.historical_rwc import get_rwc_year_data
from ..data.sources.historical_six_nations import get_six_nations_year_data
from ..data.sources.union_registry import NATION_TO_CODE
from ..models.player import Player
from .custom import CustomTournament
from .club_fixtures import load_real_club_fixtures
from .named_tournaments import TOURNAMENTS
from .real_fixtures import RealFixture, load_real_fixtures
from .real_squads import club_squad_for_team
from .report import TournamentReport
from .tournament import Tournament
from .world_cup_2027 import POOLS_2027

AnyTournament = Union[Tournament, CustomTournament]
Pools = Dict[str, List[str]]  # the names of the teams; one pool without a name if there are none

DEFAULT_SEASON = "2026"  # also the latest one with real squads
DEFAULT_PNC_SEASON = "2025"


@dataclass(frozen=True)
class Competition:
    title: Callable[[dict], str]
    run: Callable[[AnyTournament, dict], TournamentReport]
    entrants: Callable[[dict], Pools]
    # The players an entrant picks its line-ups from.
    squad: Callable[[dict, str], List[Player]]
    # The code of its logo and its trophy.
    code: Callable[[dict], str]
    # A replay from another era: every team starts with a level ranking.
    historical: bool = False
    # Clubs have no official ranking.
    team_kind: str = "nation"


def _run_real(t: Tournament, setup: dict) -> TournamentReport:
    key, seed = setup["key"], setup.get("seed")
    if key == "nations_championship":
        return t.run_nations_championship(int(setup.get("season", DEFAULT_SEASON)), seed=seed)
    if key == "rugby_europe_championship":
        return t.run_rugby_europe_championship(setup.get("season", DEFAULT_SEASON), seed=seed)
    if key == "pacific_nations_cup":
        return t.run_pacific_nations_cup(setup.get("season", DEFAULT_PNC_SEASON), seed=seed)
    return t.run_real(key, season=setup.get("season", DEFAULT_SEASON), seed=seed)


def _who_plays(fixtures: List[RealFixture]) -> Pools:
    return {"": sorted({name for fixture in fixtures for name in (fixture.home, fixture.away)})}


def _national_squad(name: str, season: str = DEFAULT_SEASON) -> List[Player]:
    return POOLS[NATION_TO_CODE[name]](season=min(season, DEFAULT_SEASON))


COMPETITIONS: Dict[str, Competition] = {
    "real": Competition(
        title=lambda s: f"{TOURNAMENTS[s['key']].name} {s.get('season', DEFAULT_SEASON)}",
        run=_run_real,
        entrants=lambda s: _who_plays(load_real_fixtures(s["key"], s["season"])),
        squad=lambda s, name: _national_squad(name, s["season"]),
        code=lambda s: s["key"],
    ),
    "real_club": Competition(
        title=lambda s: f"{LEAGUE_DISPLAY_NAMES[s['league']]} {s['season']}",
        run=lambda t, s: t.run_real_club(s["league"], season=s["season"], seed=s.get("seed")),
        entrants=lambda s: _who_plays(load_real_club_fixtures(s["league"], s["season"])),
        squad=lambda s, name: club_squad_for_team(name, int(s["season"])),
        code=lambda s: s["league"],
        team_kind="club",
    ),
    "world_cup_2027": Competition(
        title=lambda s: "Rugby World Cup 2027",
        run=lambda t, s: t.run_world_cup_2027(fixture_mode=s.get("fixture_mode", "specific"), seed=s.get("seed")),
        entrants=lambda s: {f"Pool {letter}": teams for letter, teams in POOLS_2027.items()},
        squad=lambda s, name: _national_squad(name),
        code=lambda s: "world_cup",
    ),
    "historical_world_cup": Competition(
        title=lambda s: f"Rugby World Cup {s['year']}",
        run=lambda t, s: t.run_historical_world_cup(int(s["year"]), seed=s.get("seed")),
        entrants=lambda s: get_rwc_year_data(int(s["year"]))[0],
        squad=lambda s, name: get_rwc_year_data(int(s["year"]))[1][name],
        code=lambda s: "world_cup",
        historical=True,
    ),
    "historical_six_nations": Competition(
        title=lambda s: f"Six Nations {s['year']}",
        run=lambda t, s: t.run_historical_six_nations(int(s["year"]), seed=s.get("seed")),
        entrants=lambda s: {"": sorted(get_six_nations_year_data(int(s["year"])))},
        squad=lambda s, name: get_six_nations_year_data(int(s["year"]))[name],
        code=lambda s: "six_nations",
        historical=True,
    ),
    "historical_rugby_championship": Competition(
        title=lambda s: f"The Rugby Championship {s['year']}",
        run=lambda t, s: t.run_historical_rugby_championship(int(s["year"]), seed=s.get("seed")),
        entrants=lambda s: {"": sorted(get_rugby_championship_year_data(int(s["year"]))[0])},
        squad=lambda s, name: get_rugby_championship_year_data(int(s["year"]))[0][name],
        code=lambda s: "rugby_championship",
        historical=True,
    ),
    "custom": Competition(
        title=lambda s: s.get("title") or "Custom tournament",
        run=lambda t, s: t.run(pool_count=int(s.get("pool_count", 2)), seed=s.get("seed")),
        entrants=lambda s: {},  # whoever is sent along
        squad=lambda s, name: [],
        code=lambda s: "custom",
    ),
}


def new_tournament(kind: str, setup: dict, **tournament_args) -> AnyTournament:
    """`tournament_args`: see `Tournament.__init__`."""
    if kind == "custom":
        return CustomTournament(format=setup.get("format", "round_robin"), codes=setup.get("codes"), **tournament_args)
    return Tournament(historical=COMPETITIONS[kind].historical, **tournament_args)


def year_of(setup: dict) -> str:
    """Of which year it is, "" for one the user has made up."""
    if setup["type"] == "world_cup_2027":
        return "2027"
    return str(setup.get("year") or setup.get("season") or "")
