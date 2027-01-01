"""`TournamentReport`/`BracketRound` - the shared result shape every
`Tournament.run_*` method (wherever it actually lives - several now live in
sibling modules, see `tournament.py`'s own module docstring) hands back.
Split out of `tournament.py` on its own so those sibling modules can import
this shape without importing `Tournament` itself (which would be a circular
import, since `tournament.py` imports THEM for its own thin dispatch
methods)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from ..engine.results import MatchResult
from ..models.position import Position
from .fixtures import Fixture
from .home_grown import HomeGrownAverage
from .standings import Standings
from .tournament_stats import PlayerTournamentStats, TeamTournamentStats, top_scorers


@dataclass
class BracketRound:
    stage: str
    fixtures: List[Fixture]
    results: List[MatchResult] = field(default_factory=list)


@dataclass
class TournamentReport:
    name: str
    standings: Optional[Standings] = None
    results: List[MatchResult] = field(default_factory=list)
    pools: Optional[Dict[str, Standings]] = None
    bracket: List[BracketRound] = field(default_factory=list)
    champion: Optional[str] = None
    # Tournament-wide awards (see `tournament_stats.py`), filled in by
    # `attach_tournament_awards` at the end of every `run_*` method.
    team_stats: Dict[str, TeamTournamentStats] = field(default_factory=dict)
    player_stats_aggregate: Dict[tuple, PlayerTournamentStats] = field(default_factory=dict)
    team_of_tournament: Dict[Position, PlayerTournamentStats] = field(default_factory=dict)
    player_of_tournament: Optional[PlayerTournamentStats] = None
    # How many home-grown players each club named, in leagues that ask for them.
    qualification_report: Dict[str, HomeGrownAverage] = field(default_factory=dict)

    @property
    def winner(self) -> Optional[str]:
        """The champion. A competition without a final is won by whoever is on top of its table."""
        table = self.standings.table() if self.standings else []
        return self.champion or (table[0].team if table else None)

    def print_report(self) -> None:
        print(f"\n=== {self.name} ===")
        for result in self.results:
            print(f"  {result.scoreline()}")
        if self.pools:
            for pool_name, standings in self.pools.items():
                print(f"\n-- {pool_name} --")
                standings.print_table()
        if self.standings:
            print()
            self.standings.print_table()
        for rnd in self.bracket:
            print(f"\n-- {rnd.stage} --")
            for r in rnd.results:
                print(f"  {r.scoreline()}")
        if self.champion:
            print(f"\nChampion: {self.champion}")
        if self.team_stats:
            print("\n-- Team tournament stats --")
            for s in self.team_stats.values():
                print(
                    f"  {s.team}: {s.played} played, {s.tries} tries, {s.penalty_goals} pens, "
                    f"{s.drop_goals} drop goals, {s.turnovers_won} turnovers won, "
                    f"{s.handling_errors} errors, {s.penalties_conceded} pens conceded, "
                    f"{s.yellow_cards} YC / {s.red_cards} RC, avg territory {s.avg_territory_pct}%, "
                    f"{s.injuries} injuries, {s.substitutions} subs"
                )
        if self.player_stats_aggregate:
            scorers = top_scorers(self.player_stats_aggregate, 10)
            if scorers:
                print("\n-- Tournament top scorers --")
                for s in scorers:
                    print(
                        f"  {s.player.name} ({s.team}): {s.points} pts "
                        f"({s.tries} tries, {s.conversions} conv, {s.penalty_goals} pens) "
                        f"over {s.matches_started} starts"
                    )
        if self.team_of_tournament:
            print("\n-- Team of the Tournament --")
            for position, s in self.team_of_tournament.items():
                print(f"  {position.value}: {s.player.name} ({s.team}) - {s.average_rating10}")
        if self.player_of_tournament:
            s = self.player_of_tournament
            print(
                f"\nPlayer of the Tournament: {s.player.name} ({s.team}) - "
                f"average rating {s.average_rating10} over {s.matches_started} starts"
            )
