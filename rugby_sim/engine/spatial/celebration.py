"""After a try: his team-mates run to the one who scored, before everybody walks back."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Dict

from .constants import FIELD_X_MAX, FIELD_X_MIN, FIELD_Y_MAX, FIELD_Y_MIN
from .movement import move_everybody
from .phase import JOG, RUN, Phase, Stoppage
from .pitch import Point, between, distance
from .player_agent import PlayerAgent

if TYPE_CHECKING:
    from .simulation import SpatialSimulation

CELEBRATE_S = 18
# Who is further away than that doesn't come, and around one man there is room for so many.
COMES_FROM_M, ROOM_FOR = 40, 6
STANDS_AWAY_M = 3.8
FROM_THE_EDGE_M = STANDS_AWAY_M + 1.5  # so nobody disappears behind the boards
IS_THERE_M = 1.0


class Celebration(Stoppage):
    def __init__(self, scorer: PlayerAgent, seconds: float, then: Phase, title: str):
        super().__init__(seconds, then, title, still_to_play=True)
        self._scorer = scorer
        self._over_at = seconds - CELEBRATE_S
        self._huddle: Dict[PlayerAgent, Point] = {}
        self._celebrates = True

    def begin(self, sim: SpatialSimulation) -> None:
        for agent in sim.state.agents:
            agent.bound, agent.down_until = False, 0.0
        self._send_everybody(sim)
        middle = _with_room_around(self._scorer.point)
        self._scorer.go(middle, JOG)
        self._scorer.celebrating = True
        self._huddle = _around(middle, self._who_comes(sim))
        for agent, point in self._huddle.items():
            agent.go(point, RUN)

    def step(self, sim: SpatialSimulation, dt: float) -> None:
        if not self._celebrates:
            super().step(sim, dt)
            return
        self.left -= dt
        move_everybody(sim.state, dt)
        for agent, point in self._huddle.items():
            agent.celebrating = agent.celebrating or distance(agent.point, point) < IS_THERE_M
        if self.left <= self._over_at:
            self._is_over(sim)

    def _is_over(self, sim: SpatialSimulation) -> None:
        self._celebrates = False
        for agent in sim.state.agents:
            agent.celebrating = False
        self._places_for = ()
        super().begin(sim)

    def _who_comes(self, sim: SpatialSimulation) -> list:
        away = {agent: distance(agent.point, self._scorer.point) for agent in sim.state.playing(self._scorer.team_side)
                if agent is not self._scorer}
        return sorted((agent for agent in away if away[agent] < COMES_FROM_M), key=away.__getitem__)[:ROOM_FOR]


def _with_room_around(point: Point) -> Point:
    return (between(point[0], FIELD_X_MIN + FROM_THE_EDGE_M, FIELD_X_MAX - FROM_THE_EDGE_M),
            between(point[1], FIELD_Y_MIN + FROM_THE_EDGE_M, FIELD_Y_MAX - FROM_THE_EDGE_M))


def _around(middle: Point, agents: list) -> Dict[PlayerAgent, Point]:
    """A circle. In the order in which they come, so nobody has to cross it."""
    def comes_from(agent: PlayerAgent) -> float:
        return math.atan2(agent.y - middle[1], agent.x - middle[0])

    row = sorted(agents, key=comes_from)
    first = comes_from(row[0]) if row else 0.0
    angles = (first + 2 * math.pi * number / len(row) for number in range(len(row)))
    return {agent: (middle[0] + STANDS_AWAY_M * math.cos(angle), middle[1] + STANDS_AWAY_M * math.sin(angle))
            for agent, angle in zip(row, angles)}
