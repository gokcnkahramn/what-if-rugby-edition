"""The cups between countries that end with matches the fixture lists don't have: the Nations
Championship, the Rugby Europe Championship and the Pacific Nations Cup.

Their pools are replayed from the real lists. The matches for the title come from this run's
own tables by the real rule of who meets whom, they tell nothing about the real finals.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, List, Optional

from ..data.sources.nations_championship_2026 import NORTH_POOL, SOUTH_POOL
from .fixtures import Fixture
from .formats import real_competition, required
from .pool_seeding import _detect_two_pools
from .real_fixtures import RealFixture, load_real_fixtures
from .stages import Matches, Stages
from .standings import Standings

if TYPE_CHECKING:
    from .tournament import Tournament

# The pools of the Pacific Nations Cup, the same in both years it was played like this. In
# 2022 it was a table of four, in 2023 it wasn't held, and since 2026 it has four teams again.
PNC_CONFIRMED_SEASONS = {"2024", "2025"}
PNC_POOL_A = frozenset({"Fiji", "Samoa", "Tonga"})
PNC_POOL_B = frozenset({"Japan", "Canada", "USA"})

# The Rugby Europe Championship was one table of six until then.
WITHOUT_POOLS = {"2022"}


def nations_championship(t: Tournament, year: int = 2026, seed: Optional[int] = None, fixtures: Optional[List[RealFixture]] = None) -> Matches:
    """North against South, every country plays those of the other half. Then a weekend on
    neutral ground: first against first for the title, second against second, and so on."""
    fixtures = required(fixtures or load_real_fixtures("nations_championship", str(year)), "nations_championship", str(year))
    halves = {"North": sorted(NORTH_POOL), "South": sorted(SOUTH_POOL)}
    everybody = Standings([team for teams in halves.values() for team in teams])
    t.current_pools = tables = {name: Standings([]) for name in halves}
    for name, teams in halves.items():  # every result counts in both tables, so they share their rows with one
        tables[name].rows = {team: everybody.rows[team] for team in teams}
    stages = Stages(t, seed)
    yield from stages.real_list(fixtures, "Nations Championship - Round", everybody.add_result)

    finals = [
        Fixture(north.team, south.team, 1, f"Placement match ({place})" if place != "1st" else "Grand Final")
        for place, north, south in zip(("1st", "2nd", "3rd", "4th", "5th", "6th"), tables["North"].table(), tables["South"].table())
    ]
    t.current_stage = "Nations Championship - finals weekend"
    results = yield from stages.knockout_round(finals, "Finals weekend")
    return stages.report(
        f"Nations Championship {year} (real round-robin fixtures, simulated; finals weekend generated from OUR OWN simulated standings)",
        pools=tables, champion=results[0].winner.name)


def rugby_europe_championship(t: Tournament, season: str, seed: Optional[int] = None, fixtures: Optional[List[RealFixture]] = None) -> Matches:
    """Two pools of four, then the winners meet the runners-up of the other pool."""
    key = "rugby_europe_championship"
    fixtures = required(fixtures or load_real_fixtures(key, season), key, season)
    if season in WITHOUT_POOLS:
        return real_competition(t, key, season, seed, fixtures)
    return _pools_and_crossover(t, "Rugby Europe Championship", season, seed, fixtures, _detect_two_pools(fixtures, key, season), weeks=2)


def pacific_nations_cup(t: Tournament, season: str, seed: Optional[int] = None, fixtures: Optional[List[RealFixture]] = None) -> Matches:
    """Two pools of three. The last of both play for the fifth place."""
    if not fixtures and season not in PNC_CONFIRMED_SEASONS:
        raise ValueError(
            f"Pacific Nations Cup {season}: two pools of three are only confirmed for {sorted(PNC_CONFIRMED_SEASONS)}, "
            f"other seasons had a different real format."
        )
    fixtures = required(fixtures or load_real_fixtures("pacific_nations_cup", season), "pacific_nations_cup", season)
    pools = {"Pool A": PNC_POOL_A, "Pool B": PNC_POOL_B}
    # The list has the real knockout matches too, those are between the pools.
    in_pools = [one for one in fixtures if (one.home in PNC_POOL_A) == (one.away in PNC_POOL_A)]
    return _pools_and_crossover(t, "Pacific Nations Cup", season, seed, in_pools, pools, third_place="Bronze Final")


def _pools_and_crossover(
    t: Tournament, name: str, season: str, seed: Optional[int], fixtures: List[RealFixture], pools: Dict[str, frozenset],
    third_place: str = "Third-place play-off", weeks: int = 1,
) -> Matches:
    """`weeks`: between the knockout rounds. All of them are on neutral ground."""
    stages = Stages(t, seed)
    t.current_pools = tables = {pool: Standings(sorted(teams)) for pool, teams in pools.items()}
    pool_of = {team: pool for pool, teams in pools.items() for team in teams}
    yield from stages.real_list(fixtures, f"{name} - Round", lambda result: tables[pool_of[result.home.name]].add_result(result))

    one, other = (table.table() for table in tables.values())
    semis = [Fixture(one[0].team, other[1].team, 1, "Semi-final"), Fixture(other[0].team, one[1].team, 1, "Semi-final")]
    fifth = [Fixture(one[2].team, other[2].team, 1, "Fifth-place play-off")] if len(pool_of) == 6 else []
    t.current_stage = f"{name} - Semi-final"
    results = yield from stages.knockout_round(semis + fifth, "Semi-final", weeks=weeks)
    winners = [result.winner.name for result in results[:2]]
    losers = [fixture.away if fixture.home == winner else fixture.home for fixture, winner in zip(semis, winners)]
    t.current_stage = f"{name} - Final"
    final, _third = yield from stages.knockout_round(
        [Fixture(*winners, 1, "Final"), Fixture(*losers, 1, third_place)], "Final", weeks=weeks)
    return stages.report(
        f"{name} {season} (real pool-stage fixtures, simulated; knockout stage generated from OUR OWN simulated standings)",
        pools=tables, champion=final.winner.name)
