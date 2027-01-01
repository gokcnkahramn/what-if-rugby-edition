"""What a match on the Spatial Engine looks like at one moment."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .ball import Ball
from .player_agent import PlayerAgent


@dataclass
class SpatialMatchState:
    home_name: str
    away_name: str
    referee: str = ""

    # The clock everybody sees. A half ends a little after its 40 minutes, and
    # the next one starts at 40:00 again.
    clock_seconds: float = 0.0
    period_ends_at: float = 40 * 60.0
    # All that has been played, never put back: every timer counts in it.
    time: float = 0.0
    score: Dict[str, int] = field(default_factory=lambda: {"home": 0, "away": 0})

    possession: Optional[str] = None
    ball: Ball = field(default_factory=Ball)
    # Everybody who can be seen, those walking on or off or sitting in the sin
    # bin included.
    agents: List[PlayerAgent] = field(default_factory=list)

    cards: List[dict] = field(default_factory=list)
    injuries: List[dict] = field(default_factory=list)
    substitutions: List[dict] = field(default_factory=list)

    @property
    def minutes(self) -> float:
        """Minutes of the match so far: 40, or 80, for as long as a half goes on after
        its time."""
        return min(self.clock_seconds, self.period_ends_at) / 60

    @property
    def minute(self) -> int:
        return int(self.minutes)

    def name(self, side: str) -> str:
        return self.home_name if side == "home" else self.away_name

    @property
    def score_home(self) -> int:
        return self.score["home"]

    @property
    def score_away(self) -> int:
        return self.score["away"]

    def lead(self, side: str) -> int:
        return (self.score_home - self.score_away) * (1 if side == "home" else -1)

    def playing(self, side: str) -> List[PlayerAgent]:
        """Who is on the field for this side."""
        return [a for a in self.agents if a.on_field and a.team_side == side]

    def free(self, side: str) -> List[PlayerAgent]:
        """Those of them who are on their feet and can do something."""
        return [a for a in self.agents if a.on_field and a.team_side == side and a.down_until <= self.time]

    def give_ball(self, agent: PlayerAgent) -> None:
        self.ball.held_by(agent)
        self.possession = agent.team_side
