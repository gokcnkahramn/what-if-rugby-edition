"""What a match leaves behind, whichever engine played it: the result, the
statistics of both teams and of every player.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from ..models.player import Player
from ..models.position import Position
from ..models.team import Team
from .commentary import CommentaryEvent
from .rules.match_rating import match_rating


@dataclass
class TeamMatchStats:
    """What a side did in one match: what its players did (`PlayerMatchStats`), and
    what nobody in particular did."""
    tries: int = 0
    conversions: int = 0
    penalty_goals: int = 0
    drop_goals: int = 0
    # With the ball
    possessions: int = 0
    territory_pct: float = 0.0
    red_zone_possessions: int = 0  # those that got into the other side's 22
    red_zone_tries: int = 0
    carries: int = 0
    metres_gained: int = 0
    defenders_beaten: int = 0
    passes: int = 0
    kicks_attempted: int = 0  # from hand
    kicks_successful: int = 0  # those that won ground
    kicking_metres: int = 0
    handling_errors: int = 0
    turnovers_conceded: int = 0
    # Without it
    tackles_made: int = 0
    tackles_missed: int = 0
    turnovers_won: int = 0
    penalties_conceded: int = 0
    yellow_cards: int = 0
    red_cards: int = 0
    # All with the own ball: its rucks and mauls, the scrums with its put-in and
    # the lineouts with its throw ("contested"), and how many of those it won.
    rucks_won: int = 0
    rucks_lost: int = 0
    mauls: int = 0
    scrums_contested: int = 0
    scrums_won: int = 0
    lineouts_contested: int = 0
    lineouts_won: int = 0
    injuries: int = 0
    substitutions: int = 0


@dataclass
class PlayerMatchStats:
    """What one player did in one match."""
    player: Player
    team: str
    position: Optional[Position] = None  # where he played last
    minutes: float = 0
    tries: int = 0
    conversions: int = 0
    penalty_goals: int = 0
    drop_goals: int = 0
    goal_kicks_missed: int = 0
    carries: int = 0
    metres_gained: int = 0
    defenders_beaten: int = 0
    passes: int = 0
    kicks: int = 0  # from hand
    tackles_made: int = 0
    tackles_missed: int = 0
    turnovers_won: int = 0
    knock_ons: int = 0
    penalties_conceded: int = 0
    yellow_cards: int = 0
    red_cards: int = 0
    # His side's lead at the last change of the score, for the rating.
    team_score_diff: int = 0

    @property
    def points(self) -> int:
        return self.tries * 5 + self.conversions * 2 + self.penalty_goals * 3 + self.drop_goals * 3

    @property
    def rating10(self) -> float:
        """The match rating, 1 to 10 (`rules/match_rating.py`)."""
        return match_rating(self)


@dataclass
class MatchResult:
    home: Team
    away: Team
    score_home: int = 0
    score_away: int = 0
    events: List[CommentaryEvent] = field(default_factory=list)
    stats: Dict[str, TeamMatchStats] = field(default_factory=dict)
    player_stats: List[PlayerMatchStats] = field(default_factory=list)
    player_of_the_match: Optional[Player] = None
    # Who was hurt or carded, by team name; a card with its colour. A tournament
    # goes by it for the next match (`tournament/tiredness.py`).
    injured_players: List[Tuple[str, Player]] = field(default_factory=list)
    carded_players: List[Tuple[str, Player, str]] = field(default_factory=list)
    # The same for the screens, with the minute and all that is known about it.
    injury_details: List[dict] = field(default_factory=list)
    card_details: List[dict] = field(default_factory=list)
    # Team name -> zone, as the attack sees it (`rules/zones.py`) -> how often the
    # team took the ball away there, by a steal or at a set piece.
    defensive_zone_interventions: Dict[str, Dict[str, int]] = field(default_factory=dict)
    # The side that was really at home, None at a neutral venue. The browser lets
    # the crowd cheer for it.
    home_advantage_for: Optional[str] = None
    # Who won the kicking competition of a knockout match, if there was one, and its
    # kicks (`rules/knockout.py`). The score stays level, as the laws have it.
    shootout_winner: Optional[str] = None
    shootout_detail: Optional[dict] = None

    @property
    def winner(self) -> Optional[Team]:
        """Who goes through, or None after a draw."""
        if self.shootout_winner is not None:
            return self.home if self.shootout_winner == self.home.name else self.away
        if self.score_home == self.score_away:
            return None
        return self.home if self.score_home > self.score_away else self.away

    def scoreline(self) -> str:
        return f"{self.home.name} {self.score_home} - {self.score_away} {self.away.name}"

    def print_report(self) -> None:
        print(f"\n=== FULL TIME: {self.scoreline()} ===\n")
        for ev in self.events:
            print(ev)
        print()
        for team_name, s in self.stats.items():
            print(
                f"{team_name}: {s.tries} tries, {s.penalty_goals} pens, "
                f"{s.drop_goals} drop goals, {s.turnovers_won} turnovers won, "
                f"{s.handling_errors} errors, {s.penalties_conceded} pens conceded, "
                f"{s.yellow_cards} YC / {s.red_cards} RC, territory {s.territory_pct:.0f}%, "
                f"{s.injuries} injuries, {s.substitutions} subs"
            )
        if self.player_of_the_match:
            pom = next(
                (p for p in self.player_stats if p.player is self.player_of_the_match), None
            )
            extra = f" ({pom.points} pts)" if pom else ""
            print(f"\nPlayer of the Match: {self.player_of_the_match.name} ({pom.team if pom else ''}){extra}")
        top_scorers = sorted(self.player_stats, key=lambda p: p.points, reverse=True)[:5]
        if top_scorers:
            print("\nTop scorers:")
            for p in top_scorers:
                if p.points == 0:
                    continue
                print(
                    f"  {p.player.name} ({p.team}): {p.points} pts "
                    f"({p.tries} tries, {p.conversions} conv, {p.penalty_goals} pens)"
                )
