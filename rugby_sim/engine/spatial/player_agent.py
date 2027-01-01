"""One of the 30 players on the pitch."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from ...models.player import Player
from ...models.position import Position
from ...models.team import SquadSlot
from ..rules.fatigue import tires
from .pitch import Point

# Top speeds in m/s for a pace of 0 and of 100.
SLOWEST_MS, FASTEST_MS = 5.5, 9.0
# What a player with nothing left in the tank keeps of his top speed.
EXHAUSTED = 0.7
# The slowest and the fastest that anybody tires; most are close to 1.
TIRES_LEAST, TIRES_MOST = 0.3, 2.2


def top_speed_ms(player: Player) -> float:
    return SLOWEST_MS + (FASTEST_MS - SLOWEST_MS) * max(0, min(100, player.attributes.pace)) / 100


@dataclass(eq=False)  # every agent is only itself, so it can be a key
class PlayerAgent:
    """A player in his shirt, and all of him that changes during a match."""

    slot: SquadSlot
    team_side: str  # "home" or "away"
    x: float = 0.0
    y: float = 0.0
    vx: float = 0.0
    vy: float = 0.0
    max_speed_ms: float = SLOWEST_MS
    # 0 to 100. `stamina` is what is left right now, `condition` what he came
    # into the match with: he never gets fresher than that.
    stamina: float = 100.0
    condition: float = 100.0
    tires: float = 1.0

    # Where he is going, and the part of his top speed he uses for it.
    target: Optional[Point] = None
    effort: float = 1.0

    # False while he is off for a card or an injury, or walks on or off as a
    # replacement: nobody plays with him or against him then.
    on_field: bool = True
    injured: bool = False
    back_at: Optional[float] = None  # when his time in the sin bin is over
    # Until then he is on the ground, or beaten and out of it.
    down_until: float = 0.0
    # In a scrum, a ruck or a maul players may stand on top of each other.
    bound: bool = False
    came_on_at: float = 0.0  # in minutes of the match

    # Only for the picture.
    substituting: bool = False  # he is about to go off, or on his way
    new_until: float = 0.0  # stands out until then, because he has just come on
    celebrating: bool = False
    jumping: bool = False

    @classmethod
    def of(cls, player: Player, position: Position, team_side: str, point: Point = (0.0, 0.0),
           condition: float = 100.0) -> "PlayerAgent":
        agent = cls(SquadSlot(position, player), team_side, *point, max_speed_ms=top_speed_ms(player),
                    stamina=condition, condition=condition)
        agent.plays_at(position)
        return agent

    @property
    def player(self) -> Player:
        return self.slot.player

    @property
    def position(self) -> Position:
        return self.slot.position

    @property
    def point(self) -> Point:
        return self.x, self.y

    def speed_ms(self) -> float:
        """The fastest he can run now."""
        return self.max_speed_ms * (EXHAUSTED + (1 - EXHAUSTED) * self.stamina / 100)

    def plays_at(self, position: Position) -> None:
        self.slot = SquadSlot(position, self.slot.player)
        self.tires = max(TIRES_LEAST, min(TIRES_MOST, sum(tires(self.slot))))

    def go(self, target: Point, effort: float = 1.0) -> None:
        self.target, self.effort = target, effort

    def stands_at(self, point: Point) -> None:
        self.x, self.y = point
        self.stop()

    def stop(self) -> None:
        self.target, self.vx, self.vy = self.point, 0.0, 0.0
