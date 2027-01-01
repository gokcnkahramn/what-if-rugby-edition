"""The match is one phase after the other: open play, a ruck, a kick in the air, a
stoppage. Each is an object that moves everybody step by step until it begins the
next one (`SpatialSimulation.begin`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, Optional

from .movement import move_everybody
from .pitch import Point
from .player_agent import PlayerAgent

if TYPE_CHECKING:
    from .simulation import SpatialSimulation

Places = Dict[PlayerAgent, Point]

# Ways to run, as parts of the top speed.
WALK, JOG, RUN, SPRINT = 0.3, 0.5, 0.75, 1.0


class Phase:
    # The side that has the ball in it, None while nobody does.
    side: Optional[str] = None
    # After an offence of the other side it could go on with the ball: there is an advantage.
    can_play_on = False
    # Nobody plays: a half can end here, unless there is something `still_to_play`.
    ball_is_dead = False
    still_to_play = False
    clock_stands = False
    # Where the ball lies when it begins, for one that follows a stoppage.
    mark: Point = (0.0, 0.0)

    def begin(self, sim: SpatialSimulation) -> None:
        """Called once, when the phase before it is over."""

    def step(self, sim: SpatialSimulation, dt: float) -> None:
        raise NotImplementedError

    def places(self, sim: SpatialSimulation) -> Places:
        """Where everybody waits for this phase, for one that follows a stoppage."""
        return {}


class Stoppage(Phase):
    """The ball is dead and the clock runs. Everybody gets to where he is needed
    next, and replacements come on."""

    ball_is_dead = True
    # Nobody looks closely while they walk back, so they move in longer steps.
    MOVES_EVERY_S = 0.3

    def __init__(self, seconds: float, then: Phase, title: str = "", still_to_play: bool = False):
        """`title`: what the screen says meanwhile. `still_to_play`: the half
        doesn't end before `then` has been played, as after a penalty."""
        self.left = seconds
        self._ball_is_there_at = seconds / 2
        self.then = then
        self.title = title
        self.still_to_play = still_to_play
        self.side = then.side
        self._not_moved_for = 0.0
        self._places_for: tuple = ()

    def begin(self, sim: SpatialSimulation) -> None:
        for agent in sim.state.agents:
            agent.bound, agent.down_until = False, 0.0
        sim.personnel.at_a_stoppage(self.left)
        self._send_everybody(sim)

    def step(self, sim: SpatialSimulation, dt: float) -> None:
        self.left -= dt
        self._not_moved_for += dt
        if self._not_moved_for >= self.MOVES_EVERY_S:
            self._send_everybody(sim)
            move_everybody(sim.state, self._not_moved_for)
            self._not_moved_for = 0.0
        if self.left <= self._ball_is_there_at:
            sim.state.ball.lies_at(self.then.mark)
        if self.left <= 0:
            for agent in sim.state.agents:
                agent.celebrating = False
            sim.begin(self.then)

    def _send_everybody(self, sim: SpatialSimulation) -> None:
        """Again whenever somebody has come on or gone off."""
        playing = tuple(a for a in sim.state.agents if a.on_field)
        if playing == self._places_for:
            return
        self._places_for = playing
        for agent, point in self.then.places(sim).items():
            agent.go(point, JOG)
