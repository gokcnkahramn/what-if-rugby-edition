"""Competitions without any rules of their own: everybody against everybody, pools and a
knockout, and a real list of fixtures with one table."""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, List, Optional

from .fixtures import knockout_bracket, pool_stage, round_robin
from .named_tournaments import TOURNAMENTS
from .real_fixtures import RealFixture, load_real_fixtures
from .stages import Matches, Stages
from .standings import Standings

if TYPE_CHECKING:
    from .tournament import Tournament


def everybody_plays_everybody(t: Tournament, home_and_away: bool = False, seed: Optional[int] = None) -> Matches:
    teams, stages = sorted(t.known_names()), Stages(t, seed)
    t.current_standings = table = Standings(teams)
    yield from stages.generated_list(round_robin(teams, home_and_away=home_and_away), "Round-robin - Round", table.add_result)
    return stages.report("Round-robin", standings=table)


def split_into_pools(t: Tournament, pool_count: int = 2, seed: Optional[int] = None) -> Matches:
    pools, _ = pool_stage(sorted(t.known_names()), pool_count=pool_count)
    return pools_and_knockout(t, {f"Pool {i + 1}": pool for i, pool in enumerate(pools)}, "Pool stage + knockout", seed=seed)


def pools_and_knockout(
    t: Tournament, pools: Dict[str, List[str]], name: str, qualifiers_per_pool: int = 2, seed: Optional[int] = None,
    host: Optional[str] = None, opening_day: Optional[str] = None,
) -> Matches:
    """The best of each pool go on, seeded in the order of the pools. `host`: of a World Cup."""
    stages = Stages(t, seed, host)
    tables = yield from stages.pools(pools, opening_day)
    qualified = [row.team for table in tables.values() for row in table.table()[:qualifiers_per_pool]]
    champion = (yield from stages.knockout(knockout_bracket(qualified))) if len(qualified) > 1 else None
    return stages.report(name, pools=tables, champion=champion)


def real_competition(t: Tournament, key: str, season: str, seed: Optional[int] = None, fixtures: Optional[List[RealFixture]] = None) -> Matches:
    """`fixtures`: if they aren't the ones of `season` in the real lists."""
    fixtures = required(fixtures or load_real_fixtures(key, season), key, season)
    name, stages = TOURNAMENTS[key].name, Stages(t, seed)
    t.current_standings = table = Standings(teams_in(fixtures))
    yield from stages.real_list(fixtures, f"{name} - Round", table.add_result)
    return stages.report(f"{name} {season} (real fixtures, simulated)", standings=table)


def teams_in(fixtures: List[RealFixture]) -> List[str]:
    return sorted({name for fixture in fixtures for name in (fixture.home, fixture.away)})


def required(fixtures: List[RealFixture], key: str, season: str) -> List[RealFixture]:
    if not fixtures:
        raise ValueError(f"No fixtures recovered for '{key}' in {season} - the dataset may not cover that season/competition.")
    return fixtures
