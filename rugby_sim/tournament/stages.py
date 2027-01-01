"""What competitions are made of: a list of real fixtures, pools, knockout rounds.

A competition is a generator (`Matches`). It says which match comes next, is sent the
result, and returns its report in the end. Who asks for the next one decides when it is
played: `Tournament.play` one after the other, a season in turns with everything else
that is on at the same time (`season.py`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Dict, Generator, Iterable, List, Optional

from ..engine.results import MatchResult
from .dates import A_WEEK, days_after
from .fixtures import Fixture, NextMatch, next_knockout_round, round_robin
from .real_fixtures import RealFixture
from .report import BracketRound, TournamentReport
from .rounds import rounds_of
from .standings import Standings
from .tournament_stats import attach_tournament_awards

if TYPE_CHECKING:
    from .tournament import Tournament

Matches = Generator[NextMatch, MatchResult, TournamentReport]


class Stages:
    """One competition from the inside. Keeps the results, the bracket and the date, and
    tells its `Tournament` where it is. All methods but `report` are generators too, for
    `yield from`."""

    def __init__(self, tournament: Tournament, seed: Optional[int] = None, host: Optional[str] = None):
        """`seed`: of the first match, every later one has the next. `host`: who is at home in
        its own matches, all others are on neutral ground."""
        self.tournament, self.seed, self.host = tournament, seed, host
        self.results: List[MatchResult] = []
        self.bracket: List[BracketRound] = []
        self.date: Optional[str] = None  # of the last match, if anybody knows it
        tournament.current_bracket = self.bracket

    def _announce(self, matches: Iterable[NextMatch]) -> None:
        """From now on everybody knows that they will be played."""
        self.tournament.to_come.extend(matches)

    def match(self, home: str, away: str, date: Optional[str] = None, at_home: Optional[str] = None, decide_winner: bool = False):
        seed = None if self.seed is None else self.seed + len(self.results)
        result = yield NextMatch(home, away, seed, at_home, decide_winner, date)
        known = self.tournament.to_come
        del known[next(i for i, one in enumerate(known) if (one.home, one.away) == (home, away))]
        self.results.append(result)
        self.date = date or self.date
        return result

    def real_list(self, fixtures: List[RealFixture], stage: str, count: Callable[[MatchResult], None]):
        """Every match on the day it was or will be played, at home. `stage`: what comes before
        "2 of 5". `count` is told every result."""
        rounds = rounds_of(fixtures)
        self._announce(NextMatch(one.home, one.away, date=one.date or None) for one in fixtures)
        for number, matches in enumerate(rounds, start=1):
            for fixture in matches:
                self.tournament.current_stage = f"{stage} {number} of {len(rounds)}"
                count((yield from self.match(fixture.home, fixture.away, fixture.date or None, at_home=fixture.home)))

    def generated_list(self, fixtures: List[Fixture], stage: str, count: Callable[[MatchResult], None]):
        """The same for fixtures nobody has a date for, all on neutral ground."""
        rounds = max((fixture.round_no for fixture in fixtures), default=1)
        self._announce(NextMatch(one.home, one.away) for one in fixtures)
        for fixture in fixtures:
            self.tournament.current_stage = f"{stage} {fixture.round_no} of {rounds}"
            count((yield from self.match(fixture.home, fixture.away)))

    def pools(self, pools: Dict[str, List[str]], opening_day: Optional[str] = None):
        """A round robin in every pool, one matchday a week in all pools. Returns the tables."""
        tables = self.tournament.current_pools = {name: Standings(teams) for name, teams in pools.items()}
        fixtures = {name: round_robin(teams) for name, teams in pools.items()}
        days = {day: opening_day and days_after(opening_day, A_WEEK * (day - 1)) for matches in fixtures.values() for day in {one.round_no for one in matches}}
        in_order = [(one, name) for day in sorted(days) for name, matches in fixtures.items() for one in matches if one.round_no == day]
        self._announce(NextMatch(one.home, one.away, date=days[one.round_no]) for one, _name in in_order)
        for fixture, name in in_order:
            self.tournament.current_stage = f"Pool stage - Matchday {fixture.round_no} of {max(days)}"
            tables[name].add_result((yield from self._on_tour(fixture, days[fixture.round_no])))
        return tables

    def knockout_round(self, fixtures: List[Fixture], name: Optional[str] = None, date: Optional[str] = None,
                       weeks: int = 1, at_home: bool = False):
        """A match for every fixture, and never a draw. `name`: of the round, if its matches
        have different ones. Without a `date` it is so many weeks after the match before.
        `at_home`: the first team really is. Returns the results."""
        day = date or (self.date and days_after(self.date, A_WEEK * weeks))
        round_ = BracketRound(stage=name or fixtures[0].stage, fixtures=fixtures)
        self.bracket.append(round_)
        self._announce(NextMatch(one.home, one.away, date=day) for one in fixtures)
        for fixture in fixtures:
            round_.results.append((yield from self._on_tour(fixture, day, decide_winner=True, at_home=at_home)))
        return round_.results

    def knockout(self, fixtures: List[Fixture]):
        """Round after round from this first one until one is left, whose name it returns."""
        day = self.date and days_after(self.date, A_WEEK + 1)  # a World Cup begins on a Friday, these are on Saturdays
        while True:
            self.tournament.current_stage = fixtures[0].stage
            results = yield from self.knockout_round(fixtures, date=day)
            winners, day = [result.winner.name for result in results], None
            if len(winners) == 1:
                return winners[0]
            fixtures = next_knockout_round(winners)

    def _on_tour(self, fixture: Fixture, day: Optional[str], decide_winner: bool = False, at_home: bool = False):
        side = fixture.home if at_home else self.host if self.host in (fixture.home, fixture.away) else None
        return (yield from self.match(fixture.home, fixture.away, day, side, decide_winner))

    def report(self, name: str, **fields) -> TournamentReport:
        return attach_tournament_awards(TournamentReport(name=name, results=self.results, bracket=self.bracket, **fields))
