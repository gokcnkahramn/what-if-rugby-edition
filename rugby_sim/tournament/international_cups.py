"""Real international "pool stage + OUR OWN generated finals weekend" cups:
2026 Nations Championship, Rugby Europe Championship, Pacific Nations Cup -
split out of `tournament.py` since all 3 follow the same honesty convention
(replay the real pool-stage fixtures, then generate a knockout/placement
finish from this run's own simulated standings rather than claim a
not-yet-played or not-recorded real result). `Tournament.run_nations_
championship`/`run_rugby_europe_championship`/`run_pacific_nations_cup` (in
`tournament.py`) are thin wrappers that just call the matching function
here - every `self.`-prefixed name below is exactly the same `Tournament`
instance attribute/method it always was."""

from __future__ import annotations

from typing import Dict, List, Optional

from ..data.sources.nations_championship_2026 import NORTH_POOL, SOUTH_POOL
from ..engine.match_engine import MatchResult
from .fixtures import Fixture
from .pool_seeding import _detect_two_pools
from .real_fixtures import RealFixture, _group_fixtures_into_rounds, load_real_fixtures
from .report import BracketRound, TournamentReport
from .standings import Standings
from .tournament_stats import attach_tournament_awards

# Confirmed live (web search, 2026-12) only for the 2024/2025 Pacific
# Nations Cup editions - the current 6-team era. Pool membership was the
# SAME both years (unlike Rugby Europe Championship's, no promotion/
# relegation moves these specific 6 unions between pools), so it's
# hardcoded here rather than structurally detected - but this competition's
# format is NOT stable across years the way Six Nations' is: 2022 was a
# different 4-team round-robin (Fiji/Samoa/Tonga/Australia A, no pools, no
# Canada/Japan/USA at all), 2023 had no official edition at all (see
# `real_fixtures.load_real_fixtures`'s own "2023" guard), and 2026 reverted
# to a SMALLER 4-team pool-less knockout-only format that drops Samoa and
# Tonga entirely. So `run_pacific_nations_cup` is deliberately restricted to
# the 2 seasons this exact structure is confirmed for - any other season
# raises rather than silently forcing a 6-team/2-pool shape onto a real
# competition that didn't actually have one that year.
PNC_CONFIRMED_SEASONS = {"2024", "2025"}
PNC_POOL_A = frozenset({"Fiji", "Samoa", "Tonga"})
PNC_POOL_B = frozenset({"Japan", "Canada", "USA"})


def run_nations_championship(self, year: int = 2026, seed: Optional[int] = None) -> TournamentReport:
    """Replays the real 36-fixture North-pool-vs-South-pool round robin
    (see `real_fixtures.load_real_fixtures("nations_championship", ...)`
    and `data/sources/nations_championship_2026.py`), then plays the
    real competition's actual "Finals weekend" structure: each pool's
    Nth-ranked team (by our own simulated bonus-point standings, via
    `standings.py` - the same table-building logic every other
    tournament format here already reuses) plays the other pool's
    Nth-ranked team - 1st v 1st is the Grand Final, 2nd v 2nd down to
    6th v 6th a placement match, six single matches with no further
    elimination bracket.

    IMPORTANT HONESTY NOTE: as of this writing the real 2026 Finals
    weekend (27-29 Nov 2026) hasn't been played, and the real pairings
    aren't published anywhere yet - they're explicitly rank-dependent
    on the real competition's own real standings, which don't exist
    yet either. The finals pairings this method generates are entirely
    OUR OWN construction: computed from OUR engine's simulated results
    of the real round-robin fixtures, following the real competition's
    known PAIRING RULE (Nth v Nth) - not a claim or prediction about
    what the real 2026 Finals weekend will actually produce. This is
    the same honesty convention `run_world_cup_2027` already uses for
    its own not-yet-played bracket.
    """
    pool_teams = {"North": sorted(NORTH_POOL), "South": sorted(SOUTH_POOL)}
    real_fixtures: List[RealFixture] = load_real_fixtures("nations_championship", str(year))
    if not real_fixtures:
        raise ValueError(
            f"No fixtures recovered for 'nations_championship' in {year} - "
            f"the dataset may not cover that season."
        )

    pool_standings = {name: Standings(teams) for name, teams in pool_teams.items()}
    rc_rounds = _group_fixtures_into_rounds(real_fixtures)
    rc_round_of_fixture: Dict[int, int] = {}
    for round_idx, rnd in enumerate(rc_rounds):
        for fx in rnd:
            rc_round_of_fixture[id(fx)] = round_idx + 1
    rc_total_rounds = len(rc_rounds)
    self.current_stage = "Nations Championship - round-robin stage"
    self.current_pools = pool_standings
    results: List[MatchResult] = []
    counter = 0
    for fx in real_fixtures:
        round_no = rc_round_of_fixture.get(id(fx))
        self.current_stage = (
            f"Nations Championship - Round {round_no} of {rc_total_rounds}"
            if round_no else "Nations Championship - round-robin stage"
        )
        # Real round-robin fixture - genuine `fx.home` gets the real,
        # scoped home_advantage (see `MatchEngine.__init__`). The 6
        # generated finals-weekend matches below are deliberately
        # NEUTRAL - see that loop's own comment.
        result = self._play(
            fx.home, fx.away, seed=None if seed is None else seed + counter,
            home_advantage_for=fx.home,
        )
        counter += 1
        results.append(result)
        # Every real fixture here is cross-pool (a North union vs. a
        # South union - see `nations_championship_2026.py`'s pool
        # docstring), so `Standings.add_result` (generic `Standings`
        # behaviour, see `standings.py`) auto-adds a row for BOTH teams
        # involved, regardless of which pool's `Standings` object we
        # call it on - every fixture satisfies both the North and the
        # South "home/away in pool" condition below, so without
        # pruning, each pool's table would accumulate rows for every
        # team in the whole competition. We prune each pool's table
        # back to just its own 6 members immediately after every
        # result (not just once at the end of the loop) so that
        # `self.current_pools` - which live/in-progress callers such as
        # `_tournament_progress_json` read directly off this same dict
        # mid-run - is always correctly pool-separated, not just the
        # final report.
        if fx.home in NORTH_POOL or fx.away in NORTH_POOL:
            pool_standings["North"].add_result(result)
        if fx.home in SOUTH_POOL or fx.away in SOUTH_POOL:
            pool_standings["South"].add_result(result)
        for name, teams in pool_teams.items():
            standings = pool_standings[name]
            standings.rows = {t: standings.rows[t] for t in teams if t in standings.rows}

    north_table = pool_standings["North"].table()
    south_table = pool_standings["South"].table()

    def _ordinal(n: int) -> str:
        if 10 <= n % 100 <= 20:
            suffix = "th"
        else:
            suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        return f"{n}{suffix}"

    finals_fixtures: List[Fixture] = []
    for rank in range(6):
        stage = "Grand Final" if rank == 0 else f"Placement match ({_ordinal(rank + 1)})"
        finals_fixtures.append(Fixture(
            home=north_table[rank].team, away=south_table[rank].team, round_no=1, stage=stage,
        ))

    self.current_stage = "Nations Championship - finals weekend"
    finals_round = BracketRound(stage="Finals weekend (our simulation's own rank-based pairings)", fixtures=finals_fixtures)
    self.current_bracket = [finals_round]
    finals_results: List[MatchResult] = []
    for fx in finals_fixtures:
        # Rank-paired, constructed fixtures (real-world equivalent: a
        # neutral Twickenham/London finals weekend, not either team's
        # home ground - see the method docstring) - deliberately NO
        # home_advantage for either side, `home_advantage_for` left at
        # its default `None`. Every one of these 6 matches (the Grand
        # Final AND the 5 placement matches) is still a single,
        # decisive, no-rematch occasion, so all 6 get `decide_winner=True`
        # (see `MatchEngine.decide_winner`) - a genuine tie must never
        # silently default to the home side.
        result = self._play(
            fx.home, fx.away, seed=None if seed is None else seed + counter,
            decide_winner=True,
        )
        counter += 1
        finals_results.append(result)
        results.append(result)
    finals_round.results = finals_results

    # Every finals-weekend match's real decisive winner (`result.winner`
    # is now guaranteed non-None - see above), keyed by stage name, not
    # just the Grand Final's - future-proofs any later UI that wants to
    # show the full finals-weekend placements, even though nothing else
    # consumes a "placement" ranking today.
    finals_placements: Dict[str, str] = {
        fx.stage: result.winner.name for fx, result in zip(finals_fixtures, finals_results)
    }
    champion = finals_placements[finals_fixtures[0].stage]
    name = (
        f"Nations Championship {year} (real round-robin fixtures, simulated; "
        f"finals weekend generated from OUR OWN simulated standings - not a real-world prediction)"
    )
    return attach_tournament_awards(TournamentReport(
        name=name, pools=pool_standings, results=results,
        bracket=[finals_round], champion=champion,
        finals_placements=finals_placements,
    ))


def run_rugby_europe_championship(self, season: str, seed: Optional[int] = None) -> TournamentReport:
    """The real competition (confirmed live, 2025 edition's Wikipedia
    page) is two 4-team pools playing a single round-robin each, THEN a
    cross-pool "Grand Finals" knockout: each pool's winner faces the
    OTHER pool's runner-up in a semi-final, the two semi winners meet in
    the Final, the two losers meet in a Third-place play-off. Unlike
    `nations_championship`'s pools (fixed every year - North/South
    hemisphere), this competition's pool membership itself changes
    season to season (confirmed: real promotion/relegation moves teams
    between pools) and isn't recorded anywhere in this dataset, so pool
    membership is recovered structurally instead: confirmed live across
    2023-2025 that the real pool stage's fixtures are ALWAYS
    exclusively intra-pool (no team ever plays a cross-pool opponent
    during the round-robin stage itself in the data we have), so the
    two pools are exactly the two connected components of the "who
    played whom" graph built from the pool-stage fixtures alone.

    IMPORTANT HONESTY NOTE: this dataset has NO fixture rows at all for
    the real knockout stage (checked live for 2023/2024/2025 - only the
    12 pool-stage matches are ever recovered) - so, same convention as
    `run_nations_championship`'s not-yet-played finals weekend, the
    semi-final/final/third-place matches below are OUR OWN simulated
    construction from OUR engine's pool-stage results, following the
    real pairing rule (pool winner vs. other pool's runner-up) - not a
    claim about what the real knockout stage's actual historical result
    was for a past season."""
    real_fixtures: List[RealFixture] = load_real_fixtures("rugby_europe_championship", season)
    if not real_fixtures:
        raise ValueError(
            f"No fixtures recovered for 'rugby_europe_championship' in {season} - "
            f"the dataset may not cover that season."
        )
    pool_teams = _detect_two_pools(real_fixtures, "rugby_europe_championship", season)
    pool_names = sorted(pool_teams.keys(), key=lambda name: sorted(pool_teams[name])[0])
    pool_standings = {name: Standings(sorted(pool_teams[name])) for name in pool_names}

    rec_rounds = _group_fixtures_into_rounds(real_fixtures)
    rec_round_of_fixture: Dict[int, int] = {}
    for round_idx, rnd in enumerate(rec_rounds):
        for fx in rnd:
            rec_round_of_fixture[id(fx)] = round_idx + 1
    rec_total_rounds = len(rec_rounds)
    self.current_stage = "Rugby Europe Championship - pool stage"
    self.current_pools = pool_standings
    results: List[MatchResult] = []
    counter = 0
    pool_of_team = {team: name for name, teams in pool_teams.items() for team in teams}
    for fx in real_fixtures:
        round_no = rec_round_of_fixture.get(id(fx))
        self.current_stage = (
            f"Rugby Europe Championship - Round {round_no} of {rec_total_rounds}"
            if round_no else "Rugby Europe Championship - pool stage"
        )
        result = self._play(
            fx.home, fx.away, seed=None if seed is None else seed + counter,
            home_advantage_for=fx.home,
        )
        counter += 1
        results.append(result)
        pool_standings[pool_of_team[fx.home]].add_result(result)

    tables = {name: pool_standings[name].table() for name in pool_names}
    winner = {name: tables[name][0].team for name in pool_names}
    runner_up = {name: tables[name][1].team for name in pool_names}

    semi_fixtures = [
        Fixture(home=winner[pool_names[0]], away=runner_up[pool_names[1]], round_no=1, stage="Semi-final"),
        Fixture(home=winner[pool_names[1]], away=runner_up[pool_names[0]], round_no=1, stage="Semi-final"),
    ]
    self.current_stage = "Rugby Europe Championship - Semi-final"
    semi_round = BracketRound(stage="Semi-final", fixtures=semi_fixtures)
    self.current_bracket = [semi_round]
    semi_results: List[MatchResult] = []
    for fx in semi_fixtures:
        # Knockout, neutral-style occasion (real venue is whichever
        # pool-topping side is hosting, but which side that is varies by
        # season and isn't recorded in this dataset) - no home
        # advantage either way, same convention `run_nations_
        # championship`'s generated finals already use.
        result = self._play(
            fx.home, fx.away, seed=None if seed is None else seed + counter, decide_winner=True,
        )
        counter += 1
        semi_results.append(result)
        results.append(result)
    semi_round.results = semi_results

    finalists = [r.winner.name if r.winner else fx.home for fx, r in zip(semi_fixtures, semi_results)]
    third_place_pair = [
        (fx.away if (r.winner and r.winner.name == fx.home) else fx.home)
        for fx, r in zip(semi_fixtures, semi_results)
    ]

    final_fixture = Fixture(home=finalists[0], away=finalists[1], round_no=1, stage="Final")
    third_place_fixture = Fixture(home=third_place_pair[0], away=third_place_pair[1], round_no=1, stage="Third-place play-off")
    self.current_stage = "Rugby Europe Championship - Final"
    final_round = BracketRound(stage="Final", fixtures=[final_fixture, third_place_fixture])
    self.current_bracket = [semi_round, final_round]
    final_results: List[MatchResult] = []
    for fx in (final_fixture, third_place_fixture):
        result = self._play(
            fx.home, fx.away, seed=None if seed is None else seed + counter, decide_winner=True,
        )
        counter += 1
        final_results.append(result)
        results.append(result)
    final_round.results = final_results

    champion = final_results[0].winner.name if final_results[0].winner else None
    name = (
        f"Rugby Europe Championship {season} (real pool-stage fixtures, simulated; "
        f"knockout stage generated from OUR OWN simulated standings - not a real-world prediction)"
    )
    return attach_tournament_awards(TournamentReport(
        name=name, pools=pool_standings, results=results,
        bracket=[semi_round, final_round], champion=champion,
    ))


def run_pacific_nations_cup(self, season: str, seed: Optional[int] = None) -> TournamentReport:
    """Real format (confirmed live for 2024/2025): Pool A (Fiji, Samoa,
    Tonga) and Pool B (Japan, Canada, USA) each play a round-robin, then
    the top 2 of each pool cross over - Pool A's winner faces Pool B's
    runner-up and vice versa in the semis, semi winners meet in the
    Grand Final, semi losers in the Bronze Final, and (since a 3-team
    pool always leaves exactly one team out of the semis) the two
    pools' 3rd-placed teams meet in a Fifth-place play-off - 4
    knockout matches in total, same shape `run_rugby_europe_
    championship` already uses for its own 2-pool crossover, plus this
    competition's extra Fifth-place match.

    IMPORTANT HONESTY NOTE: same convention as `run_rugby_europe_
    championship` - the real dataset's recovered fixtures for this
    competition mix pool-stage AND knockout-stage matches together with
    no stage tag to tell them apart, so the knockout matches below are
    entirely OUR OWN simulated construction from OUR engine's own
    pool-stage results (using the real pairing rule), not a replay of
    the real historical knockout pairings/results for that season."""
    if season not in PNC_CONFIRMED_SEASONS:
        raise ValueError(
            f"Pacific Nations Cup {season}: this project only has a confirmed real 2-pool "
            f"format for {sorted(PNC_CONFIRMED_SEASONS)} - other seasons used a "
            f"different real format (see this method's own docstring) that isn't modeled here."
        )
    real_fixtures: List[RealFixture] = load_real_fixtures("pacific_nations_cup", season)
    if not real_fixtures:
        raise ValueError(
            f"No fixtures recovered for 'pacific_nations_cup' in {season} - "
            f"the dataset may not cover that season."
        )
    pool_teams = {"Pool A": set(PNC_POOL_A), "Pool B": set(PNC_POOL_B)}
    pool_of_team = {team: name for name, teams in pool_teams.items() for team in teams}
    pool_standings = {name: Standings(sorted(teams)) for name, teams in pool_teams.items()}

    # Pool-stage fixtures only - a recovered fixture between two teams
    # from DIFFERENT pools is a real cross-pool knockout match (see the
    # docstring), not part of the round-robin pool table, so it's
    # excluded here entirely; our own knockout stage is generated fresh
    # below instead of trying to reuse these.
    pool_fixtures = [fx for fx in real_fixtures if pool_of_team.get(fx.home) == pool_of_team.get(fx.away)]
    pnc_rounds = _group_fixtures_into_rounds(pool_fixtures)
    pnc_round_of_fixture: Dict[int, int] = {}
    for round_idx, rnd in enumerate(pnc_rounds):
        for fx in rnd:
            pnc_round_of_fixture[id(fx)] = round_idx + 1
    pnc_total_rounds = len(pnc_rounds)
    self.current_stage = "Pacific Nations Cup - pool stage"
    self.current_pools = pool_standings
    results: List[MatchResult] = []
    counter = 0
    for fx in pool_fixtures:
        round_no = pnc_round_of_fixture.get(id(fx))
        self.current_stage = (
            f"Pacific Nations Cup - Round {round_no} of {pnc_total_rounds}"
            if round_no else "Pacific Nations Cup - pool stage"
        )
        result = self._play(
            fx.home, fx.away, seed=None if seed is None else seed + counter,
            home_advantage_for=fx.home,
        )
        counter += 1
        results.append(result)
        pool_standings[pool_of_team[fx.home]].add_result(result)

    table_a = pool_standings["Pool A"].table()
    table_b = pool_standings["Pool B"].table()
    semi_fixtures = [
        Fixture(home=table_a[0].team, away=table_b[1].team, round_no=1, stage="Semi-final"),
        Fixture(home=table_b[0].team, away=table_a[1].team, round_no=1, stage="Semi-final"),
    ]
    fifth_place_fixture = Fixture(home=table_a[2].team, away=table_b[2].team, round_no=1, stage="Fifth-place play-off")

    self.current_stage = "Pacific Nations Cup - Semi-final"
    semi_round = BracketRound(stage="Semi-final", fixtures=semi_fixtures + [fifth_place_fixture])
    self.current_bracket = [semi_round]
    semi_results: List[MatchResult] = []
    for fx in semi_fixtures + [fifth_place_fixture]:
        # Knockout occasion, no home advantage either way - same
        # convention `run_rugby_europe_championship`'s generated
        # crossover already uses.
        result = self._play(
            fx.home, fx.away, seed=None if seed is None else seed + counter, decide_winner=True,
        )
        counter += 1
        semi_results.append(result)
        results.append(result)
    semi_round.results = semi_results

    finalists = [r.winner.name if r.winner else fx.home for fx, r in zip(semi_fixtures, semi_results[:2])]
    third_place_pair = [
        (fx.away if (r.winner and r.winner.name == fx.home) else fx.home)
        for fx, r in zip(semi_fixtures, semi_results[:2])
    ]
    final_fixture = Fixture(home=finalists[0], away=finalists[1], round_no=1, stage="Final")
    bronze_fixture = Fixture(home=third_place_pair[0], away=third_place_pair[1], round_no=1, stage="Bronze Final")
    self.current_stage = "Pacific Nations Cup - Final"
    final_round = BracketRound(stage="Final", fixtures=[final_fixture, bronze_fixture])
    self.current_bracket = [semi_round, final_round]
    final_results: List[MatchResult] = []
    for fx in (final_fixture, bronze_fixture):
        result = self._play(
            fx.home, fx.away, seed=None if seed is None else seed + counter, decide_winner=True,
        )
        counter += 1
        final_results.append(result)
        results.append(result)
    final_round.results = final_results

    champion = final_results[0].winner.name if final_results[0].winner else None
    name = (
        f"Pacific Nations Cup {season} (real pool-stage fixtures, simulated; "
        f"knockout stage generated from OUR OWN simulated standings - not a real-world prediction)"
    )
    return attach_tournament_awards(TournamentReport(
        name=name, pools=pool_standings, results=results,
        bracket=[semi_round, final_round], champion=champion,
    ))
