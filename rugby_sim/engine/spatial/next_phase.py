"""What comes next. A phase only says what has happened. Here it is turned into a
scrum, a lineout or a kick-off, with the time everybody needs to get there."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from . import scoring
from .attack import Play
from .celebration import Celebration
from .kicks import KickInFlight, RestartKick
from .lineout import Lineout
from .maul import Maul
from .open_play import OpenPlay
from .penalties import QuickTap
from .phase import Phase, Places, Stoppage
from .pitch import Point, room, set_piece_mark
from .player_agent import PlayerAgent
from .ruck import Ruck
from .scrum import Scrum
from .shapes import Defence

if TYPE_CHECKING:
    from .simulation import SpatialSimulation

# Seconds from the whistle until the ball is in play again. Together they make
# the 44 of 80 minutes in which nobody plays.
SCRUM_S, LINEOUT_S, PENALTY_TO_TOUCH_S = 62, 29, 44
SHOT_AT_GOAL_S, CONVERSION_S = 58, 75
KICK_OFF_S, DROP_OUT_S, QUICK_TAP_S = 20, 24, 5
_MORE_OR_LESS = 0.2

# How far a restart goes. A short kick-off is there to be won back.
_DEEP, _SHORT, _GOES_SHORT = (24, 36), (12, 18), 0.35
_DROP_OUT = (30, 48)
_DEEP_HANG_S, _SHORT_HANG_S, _DROP_OUT_HANG_S = 4.0, 3.2, 3.6


class NextPhase:
    def __init__(self, sim: SpatialSimulation):
        self._sim = sim

    # -- play goes on ------------------------------------------------------------------

    def open_play(self, side: str, going: int, play: Optional[Play] = None, lines_up: Optional[Places] = None,
                  against: Optional[Defence] = None) -> None:
        self._sim.begin(OpenPlay(side, going, play, lines_up, against))

    def picks_up(self, agent: PlayerAgent) -> None:
        """Somebody has the ball, and nobody was ready for it."""
        self._sim.has_the_ball(agent)
        self.open_play(agent.team_side, _where_the_room_is(agent.point))

    def ruck(self, side: str, point: Point, going: int, tackled: PlayerAgent, tackler: Optional[PlayerAgent]) -> None:
        self._sim.begin(Ruck(side, point, going, tackled, tackler))

    def maul(self, side: str, point: Point, going: int, after_a_lineout: bool = False) -> None:
        self._sim.begin(Maul(side, point, going, after_a_lineout))

    def kick(self, kicker: PlayerAgent, kind: str, start: Point, landing: Point, hang_s: float, goes_out: bool = False,
             from_the_ground: bool = False) -> None:
        self._sim.begin(KickInFlight(kicker, kind, start, landing, hang_s, goes_out, from_the_ground))

    def drop_goal(self, kicker: PlayerAgent) -> None:
        self._sim.begin(scoring.DropGoal(kicker))

    # -- after a stoppage --------------------------------------------------------------

    def scrum(self, side: str, point: Point, still_to_play: bool = False) -> None:
        """`side` puts the ball in."""
        self._after(SCRUM_S, Scrum(side, set_piece_mark(point)), f"Scrum to {self._name(side)}", still_to_play)

    def lineout(self, side: str, point: Point, after_a_penalty: bool = False) -> None:
        """`side` throws in."""
        self._after(PENALTY_TO_TOUCH_S if after_a_penalty else LINEOUT_S, Lineout(side, point),
                    f"Lineout to {self._name(side)}", after_a_penalty)

    def kick_off(self, side: str) -> None:
        self._after(KICK_OFF_S, self.from_halfway(side), f"Kick-off by {self._name(side)}")

    def from_halfway(self, side: str) -> RestartKick:
        short = self._sim.rng.random() < _GOES_SHORT
        return RestartKick(side, 50, _SHORT if short else _DEEP, _SHORT_HANG_S if short else _DEEP_HANG_S)

    def drop_out(self, side: str, from_the_22: bool) -> None:
        """After a missed kick at goal from the 22, otherwise from the try line."""
        self._after(DROP_OUT_S, RestartKick(side, 22 if from_the_22 else 0, _DROP_OUT, _DROP_OUT_HANG_S),
                    f"Drop-out by {self._name(side)}")

    def conversion(self, scorer: PlayerAgent) -> None:
        """It belongs to the try, so the half doesn't end before it."""
        side = scorer.team_side
        kick = scoring.GoalKick(side, scoring.conversion_mark(side, scorer.point), "conversion")
        self._sim.begin(Celebration(scorer, self._about(CONVERSION_S), kick,
                                    f"Try for {self._name(side)}! The conversion comes next"))

    def shot_at_goal(self, side: str, mark: Point) -> None:
        self._after(SHOT_AT_GOAL_S, scoring.GoalKick(side, mark, "penalty"),
                    f"Penalty: {self._name(side)} kick at goal", still_to_play=True)

    def quick_tap(self, side: str, mark: Point) -> None:
        self._after(QUICK_TAP_S, QuickTap(side, mark, _where_the_room_is(mark)), f"Quick tap by {self._name(side)}",
                    still_to_play=True)

    def _after(self, seconds: float, phase: Phase, title: str, still_to_play: bool = False) -> None:
        self._sim.begin(Stoppage(self._about(seconds), phase, title, still_to_play))

    def _about(self, seconds: float) -> float:
        return seconds * self._sim.rng.uniform(1 - _MORE_OR_LESS, 1 + _MORE_OR_LESS)

    def _name(self, side: str) -> str:
        return self._sim.state.name(side)


def _where_the_room_is(point: Point) -> int:
    return 1 if room(point[1], 1) > room(point[1], -1) else -1
