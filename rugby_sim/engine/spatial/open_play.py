"""Somebody runs with the ball in his hands, or passes it on."""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, NamedTuple, Optional

from . import attack, contact, defence, kicking, mistakes, scoring
from .movement import move_everybody
from .phase import SPRINT, Phase, Places
from .pitch import OTHER, Point, ahead, distance, gained, in_touch, to_go
from .player_agent import PlayerAgent
from .shapes import Defence
from .steering import nearest

if TYPE_CHECKING:
    from .simulation import SpatialSimulation

PASS_SPEED_MS = 12.5
# Somebody who means to pass or to kick does so after this long, or as soon as an
# opponent is this close.
HOLDS_ON_S, UNDER_PRESSURE_M = (0.4, 1.1), 3.0
LAST_MOMENT_M = 2.6
# What can happen to a pass, between ordinary players.
DROPPED, DROPPED_UNDER_PRESSURE = 0.017, 1.6
FORWARD_PASS = 0.004
INTERCEPTED, INTERCEPTED_WITHIN_M = 0.006, 2.2
# Everybody decides again where to run after this long.
LOOKS_EVERY_S = 0.2
# He is through once so few of them are between him and their line.
THROUGH = 3
A_LONG_RUN_M = 18
# Whoever is caught as soon as he has a loose ball or a kick hasn't carried it.
NOT_A_RUN_M = 3.0
OFFLOAD_REACH_M = 5.0


class Flight(NamedTuple):
    """A pass on its way."""

    receiver: PlayerAgent
    start: Point
    since: float
    seconds: float


class OpenPlay(Phase):
    can_play_on = True

    def __init__(self, side: str, going: int, play: Optional[attack.Play] = None, lines_up: Optional[Places] = None,
                 against: Optional[Defence] = None):
        """`going`: to which side of the pitch the play goes. `lines_up` and
        `against`: where both sides stand; without them nobody is where he should
        be, because the ball has just changed hands."""
        self.side = side
        self.going = going
        self.play = play
        self.is_loose = against is None
        self.deep = set(against.deep) if against else set()
        # Where across the pitch everybody stands at the start, on both sides.
        self.lanes: Dict[PlayerAgent, float] = {a: point[1] for a, point in (lines_up or {}).items()}
        self.holds: Dict[PlayerAgent, float] = {a: point[1] for a, point in against.places.items()} if against else {}
        self.start: Point = (0.0, 0.0)
        self._through = False
        self._flight: Optional[Flight] = None
        self._means_to: Optional[str] = None  # "pass" or a kind of kick
        self._at = 0.0  # when he does that
        self._thought_again = False
        self._looks_at = 0.0
        self._got_it_at: Point = (0.0, 0.0)
        self._counts_from = 0.0

    def begin(self, sim: SpatialSimulation) -> None:
        self.carrier = sim.state.ball.carrier
        self.start = self.carrier.point
        if not self.deep:
            self.deep = {a for a in sim.state.playing(OTHER[self.side]) if gained(self.side, self.start[0], a.x) > 25}
        self._gets_the_ball(sim, self.carrier)
        if self.play is not None:
            self._means_to = None  # he passes at once, or runs himself
            if self.play.first is not None:
                self._throw(sim, self.play.first)
        self._look(sim)

    # -- for the other modules ------------------------------------------------------

    @property
    def runner(self) -> PlayerAgent:
        """Who has the ball, or is about to get it."""
        return self._flight.receiver if self._flight else self.carrier

    def is_through(self, agent: PlayerAgent) -> bool:
        return self._through

    @property
    def passes_soon(self) -> bool:
        """Or kicks."""
        return self._means_to is not None

    def ends_run(self, sim: SpatialSimulation, end_x: float) -> None:
        """Counts what the one with the ball has made."""
        if self.is_loose and distance(self._got_it_at, (end_x, self.carrier.y)) < NOT_A_RUN_M:
            return
        metres = sim.box.carried(self.carrier, self._counts_from, end_x)
        if metres >= A_LONG_RUN_M:
            others = sim.state.playing(OTHER[self.side])
            sim.story.tell("break", self.side, self.carrier, nearest(others, self.carrier.point), metres=metres)

    def offloads(self, sim: SpatialSimulation) -> bool:
        """Out of the tackle to somebody right behind him, if there is one."""
        carrier = self.carrier
        can = [a for a in sim.state.free(self.side) if a is not carrier and distance(a.point, carrier.point) < OFFLOAD_REACH_M
               and gained(self.side, a.x, carrier.x) > 0]
        if not can:
            return False
        self._throw(sim, nearest(can, carrier.point))
        carrier.down_until = sim.state.time + 2.0
        carrier.stop()
        return True

    def goes_to_ground(self, sim: SpatialSimulation, point: Point, tackler: PlayerAgent, maul: bool) -> None:
        if maul:
            sim.next.maul(self.side, point, self.going)
        else:
            sim.next.ruck(self.side, point, self.going, self.carrier, tackler)

    # -- step by step ------------------------------------------------------------------

    def step(self, sim: SpatialSimulation, dt: float) -> None:
        move_everybody(sim.state, dt)
        if self._flight is not None:
            self._fly(sim)
        else:
            self._carry(sim)
        if sim.phase is self and sim.state.time >= self._looks_at:
            self._look(sim)

    def _look(self, sim: SpatialSimulation) -> None:
        self._looks_at = sim.state.time + LOOKS_EVERY_S
        in_front = [a for a in sim.state.free(OTHER[self.side]) if gained(self.side, self.runner.x, a.x) > 0]
        self._through = len(in_front) <= THROUGH
        if self._flight is None:
            attack.run_with_the_ball(sim, self)
        attack.support(sim, self)
        if self._flight is not None:
            self._run_onto_the_ball(self._flight)
        defence.close_in(sim, self)

    def _carry(self, sim: SpatialSimulation) -> None:
        carrier, side = self.carrier, self.side
        sim.state.ball.held_by(carrier)
        if to_go(side, carrier.x) <= 0:
            self.ends_run(sim, carrier.x)
            scoring.score_try(sim, carrier, told_as="break" if gained(side, self._counts_from, carrier.x) > 35 else None)
        elif in_touch(carrier.y):
            self.ends_run(sim, carrier.x)
            sim.story.tell("into_touch", side, carrier, nearest(sim.state.playing(OTHER[side]), carrier.point))
            sim.next.lineout(OTHER[side], carrier.point)
        else:
            opponent = nearest(sim.state.free(OTHER[side]), carrier.point)
            away = distance(opponent.point, carrier.point) if opponent else 99.0
            if opponent and contact.gets_there(opponent, carrier, away):
                contact.tackle(sim, self, opponent, away)
            else:
                self._gets_rid_of_it(sim, away)

    def _gets_rid_of_it(self, sim: SpatialSimulation, away: float) -> None:
        """If he means to, and the moment has come."""
        if self._means_to is not None:
            if sim.state.time >= self._at or away < UNDER_PRESSURE_M:
                means_to, self._means_to = self._means_to, None
                if means_to != "pass":
                    kicking.kick(sim, self.carrier, means_to)
                    return
                receiver = attack.next_receiver(sim, self)
                if receiver is not None:
                    self._throw(sim, receiver)
        elif away < LAST_MOMENT_M and not self._thought_again:
            self._thought_again = True
            if sim.rng.random() < (attack.PASS_AFTER_A_BREAK if self._through else attack.LAST_MOMENT_PASS):
                receiver = attack.next_receiver(sim, self, reach=9.0)
                if receiver is not None:
                    self._throw(sim, receiver)

    # -- passes ----------------------------------------------------------------------------

    def _gets_the_ball(self, sim: SpatialSimulation, agent: PlayerAgent) -> None:
        self.carrier, self._got_it_at = agent, agent.point
        sim.has_the_ball(agent)
        # Only what he makes beyond the gain line counts.
        self._counts_from = agent.x if gained(self.side, self.start[0], agent.x) > 0 else self.start[0]
        self._thought_again = False
        self._at = sim.state.time + sim.rng.uniform(*HOLDS_ON_S)
        self._means_to = kicking.means_to(sim, self) or ("pass" if attack.means_to_pass(sim, self) else None)

    def _throw(self, sim: SpatialSimulation, receiver: PlayerAgent) -> None:
        passer = self.carrier
        if gained(self.side, self._counts_from, passer.x) >= 2:
            self.ends_run(sim, passer.x)
        sim.box.note(passer, passes=1)
        self._flight = Flight(receiver, passer.point, sim.state.time, max(0.2, distance(passer.point, receiver.point) / PASS_SPEED_MS))
        self._run_onto_the_ball(self._flight)

    def _run_onto_the_ball(self, flight: Flight) -> None:
        """Forward, but he stays behind the one who has passed."""
        receiver = flight.receiver
        x = ahead(self.side, flight.start[0], -attack.BEHIND_M)
        receiver.go((x, receiver.y + receiver.vy * 0.3), attack.runs_onto_it(receiver) if self.lanes else SPRINT)

    def _fly(self, sim: SpatialSimulation) -> None:
        flight = self._flight
        part = (sim.state.time - flight.since) / flight.seconds
        sim.state.ball.flies(flight.start, flight.receiver.point, min(1.0, part))
        if part >= 1:
            self._flight = None
            self._comes_to(sim, flight.receiver)

    def _comes_to(self, sim: SpatialSimulation, receiver: PlayerAgent) -> None:
        passer, rng = self.carrier, sim.rng
        opponent = nearest(sim.state.free(OTHER[self.side]), receiver.point)
        close = opponent is not None and distance(opponent.point, receiver.point) < INTERCEPTED_WITHIN_M
        if close and rng.random() < INTERCEPTED:
            sim.box.lost_the_ball(self.side, won_by=opponent)
            sim.next.picks_up(opponent)
        elif rng.random() < FORWARD_PASS:
            sim.box.lost_the_ball(self.side)
            sim.story.tell("forward_pass", self.side, passer)
            sim.next.scrum(OTHER[self.side], receiver.point)
        elif rng.random() < DROPPED * mistakes.clumsiness(sim, receiver) * (DROPPED_UNDER_PRESSURE if close else 1.0):
            mistakes.knock_on(sim, receiver, receiver.point)
        else:
            defence.fooled(sim, receiver)
            self._gets_the_ball(sim, receiver)
