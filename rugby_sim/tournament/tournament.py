"""Who takes part in a competition, how its matches are played, and what every result changes.

Which match comes when is up to the competition itself (see `stages.py`): `formats.py` has
those without rules of their own, `club_leagues.py` the domestic leagues and European cups,
`international_cups.py` the cups between countries, `world_cup_runner.py` the World Cups and
`historical_replays.py` the Six Nations and Rugby Championships of the past. The short
methods at the end play one of them from the first match to the last.
"""

from __future__ import annotations

from collections import deque
from typing import Deque, Dict, Iterable, List, Optional, Tuple

from ..data.sources.club_strength import club_legacy_rating
from ..engine.match_engine import MatchEngine
from ..engine.results import MatchResult
from ..models.player import Player
from ..models.team import Team
from . import club_leagues, formats, historical_replays, international_cups, world_cup_runner
from .availability import TournamentAvailability
from .fixtures import NextMatch
from .matchday_team import MatchdayTeam, name_the_team
from .rankings import TeamRankingTracker, blended_national_rating
from .report import BracketRound, TournamentReport
from .stages import Matches
from .standings import Standings
from .team_sheet import TeamSheet


class Tournament:
    """Who takes part, by the name in the fixture list: `teams` with one line-up for every
    match, `squads` with everybody who can be picked, and before each match the best line-up
    of those who are neither hurt nor suspended. A name is in one of the two, never in both."""

    def __init__(
        self, teams: Optional[Dict[str, Team]] = None, squads: Optional[Dict[str, List[Player]]] = None,
        my_team: Optional[str] = None, pause_hook=None, on_match_played=None,
        rankings: Optional[TeamRankingTracker] = None, is_world_cup: bool = False,
        availability: Optional[TournamentAvailability] = None, historical: bool = False,
        club_code_by_name: Optional[Dict[str, str]] = None,
        saved_results: Optional[SavedResults] = None, codes: Optional[Dict[str, str]] = None,
        sheet: Optional[TeamSheet] = None,
    ):
        """`my_team`/`pause_hook`: a fixture of `my_team` is not simulated but
        handed to `pause_hook(home, away, seed, decide_winner=,
        home_advantage_for=)`, with a `MatchdayTeam` for each side, which
        returns the `MatchResult` once the user has played it. `sheet`: how
        the user wants `my_team` to line up.

        `on_match_played(home_name, away_name, result)` is called after every
        fixture, whoever played it.

        `rankings`/`availability`: pass existing ones to carry team ratings,
        injuries and suspensions from one competition into the next (a
        season). `historical`: without `rankings`, start every team level
        instead of from today's real world ranking.
        `is_world_cup` doubles every ranking change, as World Rugby does.
        `club_code_by_name`: team name -> club registry code, for clubs.

        `saved_results`: matches that were played before the game was closed.
        Each is counted like any other match instead of being played again.
        `codes`: team name -> code of its crest and shirts, for names that
        belong to no real team."""
        self.teams = teams or {}
        self.squads = squads or {}
        self.availability = availability if availability is not None else TournamentAvailability()
        self.my_team = my_team
        self._sheets = {name: TeamSheet(team.lineup) for name, team in self.teams.items()}
        if sheet is not None and my_team is not None:
            self._sheets[my_team] = sheet
        self.pause_hook = pause_hook
        self.on_match_played = on_match_played
        self.saved_results = saved_results if saved_results is not None else SavedResults()
        self.rankings = rankings if rankings is not None else TeamRankingTracker(use_real_seed=not historical)
        self.is_world_cup = is_world_cup
        self.club_code_by_name = club_code_by_name
        self.codes = codes or {}
        # Where the competition is right now, for a screen that is shown
        # while it still runs. It keeps filling the same tables and bracket.
        self.current_stage: Optional[str] = None
        self.current_date: Optional[str] = None  # YYYYMMDD, if anybody knows it
        self.current_standings: Optional[Standings] = None
        self.current_pools: Optional[Dict[str, Standings]] = None
        self.current_bracket: List[BracketRound] = []
        self.current_qualification: Dict[str, object] = {}  # the quota for home-grown players, by club
        # Every match that is known but hasn't been played, in the order they come.
        self.to_come: List[NextMatch] = []

    def known_names(self) -> set:
        return set(self.teams) | set(self.squads)

    def squad(self, name: str) -> List[Player]:
        """Everybody `name` can pick from."""
        if name not in self.known_names():
            raise ValueError(f"No team or squad for '{name}' was given to Tournament(...).")
        return self.squads[name] if name in self.squads else self.teams[name].lineup.matchday_squad()

    def _names_its_team(self, name: str) -> MatchdayTeam:
        code = self.teams[name].short_code if name in self.teams else self.codes.get(name)
        return name_the_team(name, self.squad(name), self.availability, code, self._sheets.get(name), self.current_date)

    def _legacy_rating_for(self, name: str, team: Team) -> float:
        """The `MatchEngine.team_legacy_rating` value for one fixture side
        - a real club (`self.club_code_by_name` set for this name) gets
        `club_strength.club_legacy_rating`'s squad+%capped+European-Cup
        blend; everything else (a union, a historical XV, Legends, a
        user's own custom side) gets the real ranking snapshot blended
        with this match's own squad quality (`blended_national_rating`)."""
        club_code = (self.club_code_by_name or {}).get(name)
        if club_code is not None:
            return club_legacy_rating(club_code, team)
        return blended_national_rating(self.rankings.rating(name), team.lineup.squad_quality_score())

    def play(self, matches: Matches) -> TournamentReport:
        """A whole competition, one match after the other."""
        result = None
        while True:
            try:
                coming = matches.send(result)
            except StopIteration as over:
                return over.value
            result = self.play_match(coming)

    def play_match(self, match: NextMatch) -> MatchResult:
        self.current_date = match.date
        result = self.saved_results.take(match.home, match.away) or self._play_new(match)
        self._count(match, result)
        return result

    def _play_new(self, match: NextMatch) -> MatchResult:
        """Simulates the fixture, or hands it to the user if it is theirs."""
        home, away = self._names_its_team(match.home), self._names_its_team(match.away)
        if self.pause_hook is not None and self.my_team in (match.home, match.away):
            return self.pause_hook(home, away, match.seed, decide_winner=match.decide_winner, home_advantage_for=match.home_advantage_for)
        return MatchEngine(
            home.team, away.team, seed=match.seed, initial_condition={**home.condition, **away.condition},
            home_advantage_for=match.home_advantage_for, decide_winner=match.decide_winner,
            # Ratings from before this match, `_count` updates them after it.
            team_legacy_rating={
                match.home: self._legacy_rating_for(match.home, home.team),
                match.away: self._legacy_rating_for(match.away, away.team),
            },
        ).run()

    def _count(self, match: NextMatch, result: MatchResult) -> None:
        """What a finished match changes: layoffs, rankings, the running feed."""
        self.availability.record_match(result, self.current_date)
        self.rankings.record_result(
            match.home, match.away, result.score_home, result.score_away, at_home=match.home_advantage_for, is_world_cup=self.is_world_cup,
        )
        result.stage, result.date = self.current_stage, self.current_date
        if self.on_match_played is not None:
            self.on_match_played(match.home, match.away, result)

    # -- whole competitions -------------------------------------------------------------

    def run_round_robin(self, home_and_away: bool = False, seed: Optional[int] = None) -> TournamentReport:
        return self.play(formats.everybody_plays_everybody(self, home_and_away, seed))

    def run_pool_and_knockout(self, pool_count: int = 2, seed: Optional[int] = None) -> TournamentReport:
        return self.play(formats.split_into_pools(self, pool_count, seed))

    def run_real(self, tournament_key: str, season: str, seed: Optional[int] = None) -> TournamentReport:
        return self.play(formats.real_competition(self, tournament_key, season, seed))

    def run_real_club(self, league_key: str, season: str, seed: Optional[int] = None) -> TournamentReport:
        return self.play(club_leagues.club_competition(self, league_key, season, seed))

    def run_nations_championship(self, year: int = 2026, seed: Optional[int] = None) -> TournamentReport:
        return self.play(international_cups.nations_championship(self, year, seed))

    def run_rugby_europe_championship(self, season: str, seed: Optional[int] = None) -> TournamentReport:
        return self.play(international_cups.rugby_europe_championship(self, season, seed))

    def run_pacific_nations_cup(self, season: str, seed: Optional[int] = None) -> TournamentReport:
        return self.play(international_cups.pacific_nations_cup(self, season, seed))

    def run_world_cup_2027(self, fixture_mode: str = "specific", seed: Optional[int] = None) -> TournamentReport:
        return self.play(world_cup_runner.world_cup_2027(self, fixture_mode, seed))

    def run_historical_world_cup(self, year: int, seed: Optional[int] = None) -> TournamentReport:
        return self.play(world_cup_runner.historical_world_cup(self, year, seed))

    def run_historical_six_nations(self, year: int, seed: Optional[int] = None) -> TournamentReport:
        return self.play(historical_replays.historical_six_nations(self, year, seed))

    def run_historical_rugby_championship(self, year: int, seed: Optional[int] = None) -> TournamentReport:
        return self.play(historical_replays.historical_rugby_championship(self, year, seed))


class SavedResults:
    """The matches of a save, each until it is taken out by who plays whom. The same teams can
    meet again at the same ground, then the earlier match comes out first."""

    def __init__(self, results: Iterable[MatchResult] = ()):
        self._waiting: Dict[Tuple[str, str], Deque[MatchResult]] = {}
        for result in results:
            self._waiting.setdefault((result.home.name, result.away.name), deque()).append(result)

    def __bool__(self) -> bool:
        return any(self._waiting.values())

    def take(self, home: str, away: str) -> Optional[MatchResult]:
        waiting = self._waiting.get((home, away))
        return waiting.popleft() if waiting else None
