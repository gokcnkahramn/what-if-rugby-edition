"""Rugby World Cup replays - the not-yet-played 2027 draw (with its official
third-place-wildcard permutation table) and every historical professional-
era edition (1995-2023, including 1999's genuinely different 5-pool format)
- split out of `tournament.py`. `Tournament.run_world_cup_2027`/
`run_historical_world_cup` (in `tournament.py`) are thin wrappers that just
call the matching function here - every `self.`-prefixed name below is
exactly the same `Tournament` instance attribute/method it always was, and
`self._run_named_pools_and_knockout(...)` below is `Tournament`'s own
generic top-N-per-pool-advance helper, still defined on the class itself."""

from __future__ import annotations

from typing import Dict, List, Optional

from ..engine.match_engine import MatchResult
from .fixtures import Fixture, knockout_bracket, next_knockout_round, round_robin
from .report import BracketRound, TournamentReport
from .standings import Standings
from .tournament_stats import attach_tournament_awards


def run_world_cup_2027(self, fixture_mode: str = "specific", seed: Optional[int] = None) -> TournamentReport:
    """`fixture_mode`: "specific" plays each pool's round-robin in the
    fixed order the pool was drawn in; "random" shuffles each pool's
    team order first (same pools, just a different match order) -
    there's no real fixture list to replay since the tournament hasn't
    been played, only a real draw (see `world_cup_2027.py`)."""
    import random

    from .world_cup_2027 import HOST_NATION, POOLS_2027, THIRD_PLACE_PAIRINGS

    if fixture_mode not in ("specific", "random"):
        raise ValueError("fixture_mode must be 'specific' or 'random'")
    self.is_world_cup = True
    rng = random.Random(seed)
    # Real host nation (Australia, 2027) - only their own matches get
    # home_advantage; every other match (the vast majority) stays
    # neutral - see `world_cup_2027.HOST_NATION`.
    host_nation = HOST_NATION[2027]

    pool_letters = list(POOLS_2027.keys())  # ["A", "B", "C", "D", "E", "F"]
    pools = {name: list(teams) for name, teams in POOLS_2027.items()}
    if fixture_mode == "random":
        for teams in pools.values():
            rng.shuffle(teams)

    pool_standings: Dict[str, Standings] = {}
    self.current_stage = "Pool stage"
    self.current_pools = pool_standings
    all_results: List[MatchResult] = []
    counter = 0
    for pool_name, teams in pools.items():
        standings = Standings(teams)
        pool_standings[f"Pool {pool_name}"] = standings
        # See the identical fix/comment in `tournament.py`'s
        # `_run_named_pools_and_knockout` - computed from the real
        # generated fixtures' own round numbers, not re-derived from team
        # count (wrong for an odd pool size; 2027's pools are always 4,
        # so this never actually mismatched here, but stays correct if
        # that ever changes).
        pool_fixtures = round_robin(teams)
        pool_total_rounds = max((f.round_no for f in pool_fixtures), default=1)
        for fx in pool_fixtures:
            self.current_stage = f"Pool stage - Matchday {fx.round_no} of {pool_total_rounds}"
            adv = host_nation if host_nation in (fx.home, fx.away) else None
            result = self._play(
                fx.home, fx.away, seed=None if seed is None else seed + counter,
                home_advantage_for=adv,
            )
            counter += 1
            standings.add_result(result)
            all_results.append(result)
        pool_standings[f"Pool {pool_name}"] = standings

    winner_by_letter, runner_up_by_letter, third_by_letter = {}, {}, {}
    for letter, standings in zip(pool_letters, pool_standings.values()):
        table = standings.table()
        winner_by_letter[letter] = table[0].team
        runner_up_by_letter[letter] = table[1].team
        third_by_letter[letter] = table[2]

    best_third_letters = sorted(
        pool_letters,
        key=lambda l: (
            third_by_letter[l].table_points,
            third_by_letter[l].points_diff,
            third_by_letter[l].points_for,
        ),
        reverse=True,
    )[:4]
    # Official permutation table: given which 4 pools' third-placed
    # teams qualified, this says which one plays the winner of Pools
    # A/B/C/D - guarantees no Round-of-16 match is a same-pool rematch.
    slot_to_source = THIRD_PLACE_PAIRINGS[frozenset(best_third_letters)]
    third_opponent = {
        slot: third_by_letter[source].team for slot, source in slot_to_source.items()
    }

    r16_pairs = [
        (winner_by_letter["A"], third_opponent["A"]),
        (winner_by_letter["B"], third_opponent["B"]),
        (winner_by_letter["C"], third_opponent["C"]),
        (winner_by_letter["D"], third_opponent["D"]),
        (winner_by_letter["E"], runner_up_by_letter["D"]),
        (winner_by_letter["F"], runner_up_by_letter["B"]),
        (runner_up_by_letter["A"], runner_up_by_letter["E"]),
        (runner_up_by_letter["C"], runner_up_by_letter["F"]),
    ]
    r16_fixtures = [
        Fixture(home=home, away=away, round_no=1, stage="round-of-16")
        for home, away in r16_pairs
    ]

    bracket: List[BracketRound] = []
    self.current_bracket = bracket
    champion: Optional[str] = None
    fxs = r16_fixtures
    while True:
        self.current_stage = fxs[0].stage
        round_results = []
        for fx in fxs:
            adv = host_nation if host_nation in (fx.home, fx.away) else None
            # Knockout fixture - a genuine tie must never silently
            # default to the home side (see `MatchEngine.decide_winner`).
            result = self._play(
                fx.home, fx.away, seed=None if seed is None else seed + counter,
                home_advantage_for=adv, decide_winner=True,
            )
            counter += 1
            round_results.append(result)
            all_results.append(result)
        round_winners = [r.winner.name for r in round_results]
        bracket.append(BracketRound(stage=fxs[0].stage, fixtures=fxs, results=round_results))
        if len(round_winners) == 1:
            champion = round_winners[0]
            break
        # QF/SF/Final bracket order hasn't been published by World Rugby
        # (only the Round of 16 pairing rule above is official), so this
        # pairs consecutive winners in bracket order - a standard,
        # unofficial progression.
        fxs = next_knockout_round(round_winners)

    return attach_tournament_awards(TournamentReport(
        name=f"Rugby World Cup 2027 ({fixture_mode} pool order, real draw + official R16 pairing)",
        pools=pool_standings, results=all_results, bracket=bracket, champion=champion,
    ))


def run_historical_world_cup(self, year: int, seed: Optional[int] = None) -> TournamentReport:
    """Replays a real past World Cup's real pool groupings (read
    straight off that edition's Wikipedia squads page - see
    `historical_rwc.get_rwc_year_data` - not hand-entered), with the
    simple top-2-per-pool-advance format every edition before 2027
    used (no third-place wildcards, unlike `run_world_cup_2027`)."""
    from ..data.sources.historical_rwc import get_rwc_year_data
    from .world_cup_2027 import HOST_NATION

    self.is_world_cup = True
    pools, _squads = get_rwc_year_data(year)
    known = self.known_names()
    missing = [name for pool in pools.values() for name in pool if name not in known]
    if missing:
        raise ValueError(
            f"Missing a Team for: {', '.join(sorted(set(missing)))} - "
            f"draft every {year} World Cup participant before running it."
        )
    # Real host nation for this edition (see `world_cup_2027.HOST_NATION`
    # - only their own matches get home_advantage; every other match
    # stays neutral. `.get` rather than `[...]` since a year this
    # dataset doesn't otherwise cover would raise elsewhere first.
    host_nation = HOST_NATION.get(year)
    if year == 1999:
        return _run_1999_world_cup(self, pools, seed=seed, host_nation=host_nation)

    return self._run_named_pools_and_knockout(
        pools, name=f"{year} Rugby World Cup (real draw, historical squads)",
        qualifiers_per_pool=2, seed=seed, host_nation=host_nation,
    )


def _run_1999_world_cup(
    self, named_pools: Dict[str, List[str]], seed: Optional[int] = None,
    host_nation: Optional[str] = None,
) -> TournamentReport:
    """1999 is the one professional-era edition with a genuinely
    different format: 5 pools of 4, pool **winners** go straight to the
    quarter-finals (5 slots); the 5 pool **runners-up** plus the single
    best third-placed team play a quarter-final play-off round (3
    knockout matches) for the remaining 3 quarter-final slots. Every
    other edition (1995, 2003-2023) is a plain top-2-per-pool, which
    `_run_named_pools_and_knockout` already covers.

    The real 1999 play-off pairings (England v Fiji, Scotland v Samoa,
    Argentina v Ireland) came down to the actual pool letters each team
    was drawn into, not a published general rule for an arbitrary
    set of results - so this reproduces it as a letter-based pattern
    (runner-up B v runner-up C, runner-up A v runner-up D, best third
    v runner-up E) that happens to match the real bracket for the real
    1999 draw. It's the only way to generalize a one-off event, not an
    official formula - flagged here rather than presented as fact."""
    pool_standings = {pool_name: Standings(teams) for pool_name, teams in named_pools.items()}
    self.current_stage = "Pool stage"
    self.current_pools = pool_standings
    all_results: List[MatchResult] = []
    counter = 0
    for pool_name, teams in named_pools.items():
        # See the identical fix/comment in `tournament.py`'s
        # `_run_named_pools_and_knockout` - computed from the real
        # generated fixtures' own round numbers, not re-derived from team
        # count (wrong for an odd pool size; 1999's pools are always 4,
        # so this never actually mismatched here, but stays correct if
        # that ever changes).
        pool_fixtures = round_robin(teams)
        pool_total_rounds = max((f.round_no for f in pool_fixtures), default=1)
        for fx in pool_fixtures:
            # `round_robin()` already numbers each fixture's real
            # round - surfaced here so the live/paused match screen
            # shows "Pool stage - Matchday N of M", not just "Pool
            # stage" for every single match regardless of progress.
            self.current_stage = f"Pool stage - Matchday {fx.round_no} of {pool_total_rounds}"
            adv = host_nation if host_nation in (fx.home, fx.away) else None
            result = self._play(
                fx.home, fx.away, seed=None if seed is None else seed + counter,
                home_advantage_for=adv,
            )
            counter += 1
            pool_standings[pool_name].add_result(result)
            all_results.append(result)

    letters = sorted(named_pools.keys())  # ["Pool A", ..., "Pool E"]
    winners, runners_up, thirds = {}, {}, {}
    for letter in letters:
        table = pool_standings[letter].table()
        winners[letter] = table[0].team
        runners_up[letter] = table[1].team
        thirds[letter] = table[2]

    # Best third by table points/diff/for - but if that happens to be
    # pool E's own third, pair it against E's runner-up would be a
    # same-pool rematch (the two already played each other in the pool
    # stage). Real 1999 never hit this (the best third, Argentina, was
    # from pool D), so there's no real precedent for it - fall back to
    # the next-best third rather than replay a pool match in the
    # knockout stage.
    thirds_by_rank = sorted(
        letters,
        key=lambda l: (thirds[l].table_points, thirds[l].points_diff, thirds[l].points_for),
        reverse=True,
    )
    best_third_letter = next(l for l in thirds_by_rank if l != letters[4])

    playoff_pairs = [
        (runners_up[letters[1]], runners_up[letters[2]]),  # B v C
        (runners_up[letters[0]], runners_up[letters[3]]),  # A v D
        (thirds[best_third_letter].team, runners_up[letters[4]]),  # best 3rd v E
    ]
    playoff_fixtures = [
        Fixture(home=home, away=away, round_no=1, stage="quarter-final play-off")
        for home, away in playoff_pairs
    ]
    self.current_stage = "quarter-final play-off"
    playoff_results = []
    for fx in playoff_fixtures:
        adv = host_nation if host_nation in (fx.home, fx.away) else None
        # Knockout fixture - a genuine tie must never silently default
        # to the home side (see `MatchEngine.decide_winner`).
        result = self._play(
            fx.home, fx.away, seed=None if seed is None else seed + counter,
            home_advantage_for=adv, decide_winner=True,
        )
        counter += 1
        playoff_results.append(result)
        all_results.append(result)
    playoff_winners = [r.winner.name for r in playoff_results]

    bracket: List[BracketRound] = [
        BracketRound(stage="quarter-final play-off", fixtures=playoff_fixtures, results=playoff_results),
    ]
    self.current_bracket = bracket
    qf_teams = [winners[l] for l in letters] + playoff_winners
    champion: Optional[str] = None
    round_teams = qf_teams
    first_round = True
    while len(round_teams) >= 2:
        fxs = knockout_bracket(round_teams) if first_round else next_knockout_round(round_teams)
        first_round = False
        self.current_stage = fxs[0].stage
        round_results = []
        for fx in fxs:
            adv = host_nation if host_nation in (fx.home, fx.away) else None
            # Knockout fixture - a genuine tie must never silently
            # default to the home side (see `MatchEngine.decide_winner`).
            result = self._play(
                fx.home, fx.away, seed=None if seed is None else seed + counter,
                home_advantage_for=adv, decide_winner=True,
            )
            counter += 1
            round_results.append(result)
            all_results.append(result)
        round_winners = [r.winner.name for r in round_results]
        bracket.append(BracketRound(stage=fxs[0].stage, fixtures=fxs, results=round_results))
        if len(round_winners) == 1:
            champion = round_winners[0]
            break
        round_teams = round_winners

    return attach_tournament_awards(TournamentReport(
        name="1999 Rugby World Cup (real draw, historical squads, "
             "5-pool + quarter-final play-off format)",
        pools=pool_standings, results=all_results, bracket=bracket, champion=champion,
    ))
