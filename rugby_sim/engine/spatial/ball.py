"""The ball."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .pitch import Point
from .player_agent import PlayerAgent


@dataclass
class Ball:
    x: float = 0.0
    y: float = 0.0
    carrier: Optional[PlayerAgent] = None

    @property
    def point(self) -> Point:
        return self.x, self.y

    def held_by(self, agent: PlayerAgent) -> None:
        self.carrier = agent
        self.x, self.y = agent.x, agent.y

    def lies_at(self, point: Point) -> None:
        self.carrier = None
        self.x, self.y = point

    def flies(self, start: Point, end: Point, part: float) -> None:
        """`part` of the way from one point to the other, 0 to 1."""
        self.carrier = None
        self.x = start[0] + (end[0] - start[0]) * part
        self.y = start[1] + (end[1] - start[1]) * part
