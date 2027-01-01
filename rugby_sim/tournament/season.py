"""A season: every competition of a year at the same time, each match when its day comes.

Layoffs, tired legs and the world ranking go from one competition into the next. All of it
runs on one background thread, which stops when the user's team has a match or its
transfer window opens (see `pausable.py`). Who takes part is up to `season_plan.py`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Callable, Dict, Iterable, List, Optional

from ..engine.results import MatchResult
from ..models.player import Player
from . import club_leagues, international_cups, world_cup_runner
from .availability import TournamentAvailability
from .fixtures import NextMatch
from .formats import real_competition
from .pausable import PausableSession
from .rankings import TeamRankingTracker
from .report import TournamentReport
from .season_plan import SeasonFixtureBlock
from .stages import Matches
from .tournament import SavedResults, Tournament

if TYPE_CHECKING:
    from ..career.career import Career
    from ..career.market import Market


class SeasonPart:
    """One competition of a season while it is played. `next`: its next match, None once it is
    over and has a `report`."""

    def __init__(self, block: SeasonFixtureBlock, tournament: Tournament, matches: Matches):
        self.block, self.tournament, self._matches = block, tournament, matches
        self.results: List[MatchResult] = []
        self.report: Optional[TournamentReport] = None
        self.next: Optional[NextMatch] = None
        self._go_on(None)

    @property
    def winner(self) -> Optional[str]:
        """None while it isn't over."""
        return self.report.winner if self.report and self.block.can_be_won else None

    def play_next(self) -> None:
        result = self.tournament.play_match(self.next)
        self.results.append(result)
        self._go_on(result)

    def _go_on(self, result: Optional[MatchResult]) -> None:
        try:
            self.next = self._matches.send(result)
        except StopIteration as over:
            self.next, self.report = None, over.value


@dataclass
class SeasonSession(PausableSession):
    """One season: the plan, what the user decided before it started, and everything that has
    happened so far. Before it starts its `status` is "summer" (see `career/seasons.py`)."""

    nation_code: str  # a union short code, or (when team_kind == "club") a club code
    year: int
    blocks: List[SeasonFixtureBlock]
    career: Career  # what goes on from one season to the next
    team_kind: str = "nation"  # "nation" | "club"
    # `my_team`'s players. The window in the middle of the season adds to it.
    squad: List[Player] = field(default_factory=list)
    seed: Optional[int] = None
    transfer_log: List[dict] = field(default_factory=list)  # see `career.market.transfer_line`
    window_is_over: bool = False  # the one in the middle of a club's season
    market: Optional[Market] = None  # of the window that is open, as soon as anybody asks for it

    # -- so far ---------------------------------------------------------
    availability: TournamentAvailability = field(default_factory=TournamentAvailability)
    rankings: TeamRankingTracker = field(default_factory=TeamRankingTracker)
    parts: List[SeasonPart] = field(default_factory=list)  # one for every block, in their order
    part: Optional[SeasonPart] = None  # whose match is on, or was the last one

    def __post_init__(self) -> None:
        self.rankings.at_first = self.career.ranking

    @property
    def finished(self) -> bool:
        return bool(self.parts) and all(part.report for part in self.parts)


def known_matches(block: SeasonFixtureBlock, year: int) -> List[NextMatch]:
    """Of a competition that hasn't begun: everything but its knockout stage."""
    tournament = Tournament(squads={name: [] for name in block.team_names})
    matches = _matches_of(block, tournament, year, seed=None)
    next(matches)
    matches.close()
    return tournament.to_come


def run_season(
    session: SeasonSession,
    squads_by_block: List[Dict[str, List[Player]]],
    pause_hook: Callable,
    before_match: Callable[[Optional[str]], None] = lambda day: None,
    saved_results: Iterable[MatchResult] = (),
) -> None:
    """`squads_by_block[i]` needs a squad for every name in `session.blocks[i].team_names`.
    `before_match` is told the day of every match before it is played. `saved_results` are the
    matches from before a restart (see `Tournament`)."""
    saved = SavedResults(saved_results)
    for block, squads in zip(session.blocks, squads_by_block):
        tournament = Tournament(
            squads=squads, my_team=session.my_team, pause_hook=pause_hook,
            on_match_played=lambda home, away, result: session.all_results.append(result),
            rankings=session.rankings, availability=session.availability, saved_results=saved, sheet=session.sheet,
        )
        session.parts.append(SeasonPart(block, tournament, _matches_of(block, tournament, session.year, session.seed)))
    while waiting := [part for part in session.parts if part.next]:
        # Of two on the same day, the one whose competition comes first in the plan.
        session.part = part = min(waiting, key=lambda one: one.next.date or "")
        session.tournament = part.tournament
        before_match(part.next.date)
        part.play_next()


def _matches_of(block: SeasonFixtureBlock, t: Tournament, year: int, seed: Optional[int]) -> Matches:
    season, fixtures = str(year), block.fixtures
    if block.kind == "real_club":
        return club_leagues.club_competition(t, block.key, season, seed, fixtures, block.pools)
    if block.kind == "world_cup_2027":
        return world_cup_runner.world_cup_2027(t, seed=seed)
    if block.kind == "historical_world_cup":
        return world_cup_runner.historical_world_cup(t, int(block.key), seed)
    if block.key == "nations_championship":
        return international_cups.nations_championship(t, year, seed, fixtures)
    if block.key == "rugby_europe_championship":
        return international_cups.rugby_europe_championship(t, season, seed, fixtures)
    if block.key == "pacific_nations_cup":
        return international_cups.pacific_nations_cup(t, season, seed, fixtures)
    return real_competition(t, block.key, season, seed, fixtures)
