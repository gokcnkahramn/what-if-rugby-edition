"""The Rugby World Cup: every edition from 1995 to 2023 as it was drawn, and the one of 2027
that nobody has played yet."""

from __future__ import annotations

import random
from typing import TYPE_CHECKING, Dict, List, Optional

from ..data.sources.historical_rwc import get_rwc_year_data
from .fixtures import Fixture, knockout_bracket
from .formats import pools_and_knockout
from .stages import Matches, Stages
from .standings import Standings
from .world_cup_2027 import HOST_NATION, OPENING_DAY, POOLS_2027, THIRD_PLACE_PAIRINGS

if TYPE_CHECKING:
    from .tournament import Tournament


def world_cup_2027(t: Tournament, fixture_mode: str = "specific", seed: Optional[int] = None) -> Matches:
    """`fixture_mode`: "specific" plays the pools in the order they were drawn in, "random" in
    another one. Only the draw is real, there is no list of fixtures yet."""
    if fixture_mode not in ("specific", "random"):
        raise ValueError("fixture_mode must be 'specific' or 'random'")
    t.is_world_cup = True
    pools, rng = {letter: list(teams) for letter, teams in POOLS_2027.items()}, random.Random(seed)
    if fixture_mode == "random":
        for teams in pools.values():
            rng.shuffle(teams)
    stages = Stages(t, seed, host=HOST_NATION[2027])
    tables = yield from stages.pools({f"Pool {letter}": teams for letter, teams in pools.items()}, OPENING_DAY[2027])
    champion = yield from stages.knockout(_round_of_16(dict(zip(pools, tables.values()))))
    return stages.report(f"Rugby World Cup 2027 ({fixture_mode} pool order, real draw + official R16 pairing)", pools=tables, champion=champion)


def _round_of_16(tables: Dict[str, Standings]) -> List[Fixture]:
    """The two best of every pool and the four best of the thirds. Who meets whom is official,
    what comes after this round isn't known yet and goes on in the order of the bracket."""
    first, second, third = ({letter: table.table()[place] for letter, table in tables.items()} for place in range(3))
    thirds_by_slot = THIRD_PLACE_PAIRINGS[frozenset(_best(third)[:4])]
    against_a_third = [(first[slot], third[thirds_by_slot[slot]]) for slot in "ABCD"]
    others = [(first["E"], second["D"]), (first["F"], second["B"]), (second["A"], second["E"]), (second["C"], second["F"])]
    return [Fixture(home.team, away.team, round_no=1, stage="round-of-16") for home, away in against_a_third + others]


def _best(rows: dict) -> List[str]:
    """The pools, that of the best of these teams first."""
    return sorted(rows, key=lambda pool: (rows[pool].table_points, rows[pool].points_diff, rows[pool].points_for), reverse=True)


def historical_world_cup(t: Tournament, year: int, seed: Optional[int] = None) -> Matches:
    """The real pools with the squads of then. Who wins them is open again."""
    t.is_world_cup = True
    pools, _squads = get_rwc_year_data(year)
    missing = {name for pool in pools.values() for name in pool} - t.known_names()
    if missing:
        raise ValueError(f"Missing a Team for: {', '.join(sorted(missing))} - draft every {year} World Cup participant before running it.")
    if year == 1999:
        return _world_cup_1999(t, pools, seed)
    return pools_and_knockout(
        t, pools, f"{year} Rugby World Cup (real draw, historical squads)", seed=seed,
        host=HOST_NATION.get(year), opening_day=OPENING_DAY.get(year),
    )


def _world_cup_1999(t: Tournament, pools: Dict[str, List[str]], seed: Optional[int]) -> Matches:
    """The only one with five pools: the winners go straight to the quarter-finals, the
    runners-up and the best of the thirds play for the other three places. Who met whom in
    those play-offs came from the letters of the real pools, no general rule was published."""
    stages = Stages(t, seed, host=HOST_NATION[1999])
    tables = yield from stages.pools(pools, OPENING_DAY[1999])
    a, b, c, d, e = letters = sorted(pools)
    first, second, third = ({pool: tables[pool].table()[place] for pool in letters} for place in range(3))
    # The third of pool E would meet the runner-up of his own pool again.
    best_third = next(pool for pool in _best(third) if pool != e)
    play_offs = [(second[b], second[c]), (second[a], second[d]), (third[best_third], second[e])]
    t.current_stage = stage = "quarter-final play-off"
    results = yield from stages.knockout_round([Fixture(home.team, away.team, 1, stage) for home, away in play_offs])
    quarter_finalists = [first[pool].team for pool in letters] + [result.winner.name for result in results]
    champion = yield from stages.knockout(knockout_bracket(quarter_finalists))
    return stages.report(
        "1999 Rugby World Cup (real draw, historical squads, 5-pool + quarter-final play-off format)", pools=tables, champion=champion)
