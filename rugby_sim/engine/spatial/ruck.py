"""After a tackle: both sides over the ball, and everybody else getting into place."""

from __future__ import annotations

from typing import TYPE_CHECKING, List, Optional

from ...models.position import FORWARDS, Position
from . import attack, kicking, penalties, shapes
from .movement import TIRES_PER_CONTACT, move_everybody, tire
from .phase import RUN, SPRINT, Phase
from .pitch import OTHER, Point, ahead, between, distance
from .player_agent import PlayerAgent
from .steering import nearest

if TYPE_CHECKING:
    from .simulation import SpatialSimulation

# How long it takes from the tackle: the player goes to ground and places the ball,
# somebody gets there to clear the others out, and the scrum-half has it.
PLACES_IT_S = 2.3
CLEARS_OUT_S, CLEARS_OUT_SPREAD_S = 1.6, 0.7
CONTESTED_S = 1.0
RUNS_THERE_MS = 5.5
BACK_FEET_M = 1.2  # so far behind the tackle the ball comes out
WAITS_FOR_THE_HALF_S = 2.5
# The scrum-half takes his time for a box kick. The laws give him five seconds.
SETS_UP_A_KICK_S = 1.8
# So often somebody close by goes for the ball on the ground.
CONTESTS, CONTESTS_WITHIN_M = 0.5, 4.5
CLEANERS = 2

# Between equal sides, for a ruck with support in time.
LOST = 0.022
PENALTY_AGAINST_THE_ATTACK, PENALTY_AGAINST_THE_DEFENCE = 0.020, 0.036
# Without support within this time all of it gets more likely for the attack.
ISOLATED_AFTER_S, ISOLATED = 1.1, 2.5


class Ruck(Phase):
    can_play_on = True

    def __init__(self, side: str, point: Point, going: int, tackled: PlayerAgent, tackler: Optional[PlayerAgent]):
        self.side = side
        self.point = point
        self.going = going
        self.tackled, self.tackler = tackled, tackler
        self.jackal: Optional[PlayerAgent] = None
        self.half: Optional[PlayerAgent] = None
        self.cleaners: List[PlayerAgent] = []
        self._out_at = 0.0
        self._isolated = 1.0
        self._is_won = False
        self._kick: Optional[str] = None  # what the side means to do with the ball it has won

    def begin(self, sim: SpatialSimulation) -> None:
        state, rng = sim.state, sim.rng
        state.ball.lies_at(self.point)
        for agent in filter(None, (self.tackled, self.tackler)):
            agent.go(self.point, RUN)
            agent.bound, agent.down_until = True, float("inf")
        self.going = attack.next_way(state, self.side, self.point[1], self.going, rng.random())
        self._who_joins(sim)
        self._line_up(sim)

    def _who_joins(self, sim: SpatialSimulation) -> None:
        state, rng, point = sim.state, sim.rng, self.point
        own = state.free(self.side)
        self.half = _half(own, point)
        self.cleaners = sorted((a for a in own if a is not self.half), key=lambda a: distance(a.point, point) + _would_rather_not(a))[:CLEANERS]
        for i, agent in enumerate(self.cleaners):
            agent.go((ahead(self.side, point[0], -0.3), point[1] + (0.6 if i else -0.6)), SPRINT)
            agent.bound = True
            tire(agent, TIRES_PER_CONTACT)
        close = nearest(state.free(OTHER[self.side]), point)
        if close is not None and distance(close.point, point) < CONTESTS_WITHIN_M and rng.random() < CONTESTS:
            self.jackal = close
            close.go((ahead(self.side, point[0], 0.5), point[1]), SPRINT)
            close.bound = True
            tire(close, TIRES_PER_CONTACT)
        support = distance(self.cleaners[0].point, point) / RUNS_THERE_MS if self.cleaners else 3.0
        self._isolated = ISOLATED if support > ISOLATED_AFTER_S else 1.0
        seconds = PLACES_IT_S + support + max(0.2, rng.gauss(CLEARS_OUT_S, CLEARS_OUT_SPREAD_S))
        self._out_at = state.time + seconds + (CONTESTED_S if self.jackal else 0.0)

    def _line_up(self, sim: SpatialSimulation) -> None:
        """Everybody who isn't in it goes where the next play needs him."""
        state = sim.state
        there = {*self.cleaners, self.tackled, self.tackler, self.jackal, self.half}
        base = self._base()
        own, others = ([a for a in state.free(side) if a not in there] for side in (self.side, OTHER[self.side]))
        self.lines_up = shapes.attack_at_a_ruck(self.side, base, self.going, own, sim.plans[self.side])
        self.against = shapes.defence_line(OTHER[self.side], self.point, self.going, others, sim.plans[OTHER[self.side]])
        for places in (self.lines_up, self.against.places):
            for agent, point in places.items():
                agent.go(point, RUN)
        if self.half is not None:
            self.half.go(base, SPRINT)

    def _base(self) -> Point:
        """Where the ball comes out."""
        return ahead(self.side, self.point[0], -BACK_FEET_M), self.point[1]

    def step(self, sim: SpatialSimulation, dt: float) -> None:
        move_everybody(sim.state, dt)
        now = sim.state.time
        if now < self._out_at:
            return
        if not self._is_won:
            if self._comes_out(sim):
                self._is_won = True
                self._thinks_of_a_kick(sim)
            return
        there = self.half is not None and distance(self.half.point, self.point) < 2.0
        if there or now > self._out_at + WAITS_FOR_THE_HALF_S:
            self._goes_on(sim)

    def _comes_out(self, sim: SpatialSimulation) -> bool:
        """False if the side with the ball doesn't get to play it."""
        rng, side, other = sim.rng, self.side, OTHER[self.side]
        sim.personnel.maybe_hurt([a for a in (self.tackled, self.tackler, self.jackal, *self.cleaners) if a is not None], "ruck")
        jackal = self.jackal or self.tackler or nearest(sim.state.playing(other), self.point)
        steals = 1.6 if self.jackal else 0.4
        better = (sim.day.rating(jackal, "tackle_technique") - sim.day.side_rating(side, "handling")) / 100
        blitz = max(0.0, sim.plans[other].defensive_style)
        if rng.random() < LOST * steals * self._isolated * between(1 + 4 * better + blitz * 0.3, 0.2, 3.0):
            self._is_lost(sim, jackal)
            return False
        if rng.random() < PENALTY_AGAINST_THE_ATTACK * steals * self._isolated * penalties.indiscipline(sim, side):
            self._get_up(sim)
            culprit = self.tackled if rng.random() < 0.6 or not self.cleaners else self.cleaners[0]
            penalties.award(sim, culprit, "attack", self.point)
            return False
        if rng.random() < PENALTY_AGAINST_THE_DEFENCE * penalties.indiscipline(sim, other):
            culprit = self.jackal or self.tackler if rng.random() < 0.55 else rng.choice(sim.state.playing(other))
            penalties.award(sim, culprit or jackal, "defence", self.point)
            if sim.phase is not self:
                return False
        sim.box.note_side(side, rucks_won=1)
        return True

    def _is_lost(self, sim: SpatialSimulation, jackal: PlayerAgent) -> None:
        self._get_up(sim)
        sim.box.note_side(self.side, rucks_lost=1)
        sim.box.lost_the_ball(self.side, won_by=jackal)
        sim.day.lifts_player(jackal.player, +1)
        sim.story.tell("jackal", jackal.team_side, jackal)
        sim.next.picks_up(jackal)

    def _thinks_of_a_kick(self, sim: SpatialSimulation) -> None:
        """As soon as the ball is won, because a box kick needs time."""
        if self.half is None or not self.half.on_field:
            self.half = _half(sim.state.free(self.side) or sim.state.playing(self.side), self.point)
            self.half.go(self.point, SPRINT)
        self._kick = kicking.at_a_ruck(sim, self.side, self.point)
        if self._kick == "box_kick":
            self._out_at = sim.state.time + SETS_UP_A_KICK_S

    def _goes_on(self, sim: SpatialSimulation) -> None:
        half = self.half
        self._get_up(sim)
        half.x, half.y = self._base()
        sim.has_the_ball(half)
        play = kicking.as_a_play(sim, half, self._kick) or attack.choose_play(sim, half, self.going, "ruck")
        if play.kick == "box_kick":
            kicking.kick(sim, half, "box_kick")
            return
        if play.name == "pick_and_go" and self.cleaners:
            sim.has_the_ball(self.cleaners[0])
        sim.next.open_play(self.side, self.going, play, self.lines_up, self.against)

    def _get_up(self, sim: SpatialSimulation) -> None:
        """Those on the ground need a moment longer."""
        now = sim.state.time
        for agent in sim.state.agents:
            agent.bound = False
        for agent, seconds in ((self.tackled, 1.6), (self.tackler, 1.0), *((c, 0.4) for c in self.cleaners), (self.jackal, 0.4)):
            if agent is not None:
                agent.down_until = now + seconds


def _would_rather_not(agent: PlayerAgent) -> float:
    """Clearing out is work for the forwards: a back only does it if he is so many
    metres closer."""
    return 0.0 if agent.position in FORWARDS else 12.0 if agent.position is Position.FLY_HALF else 5.0


def _half(agents: List[PlayerAgent], point: Point) -> Optional[PlayerAgent]:
    """Who plays the ball: the scrum-half, unless he is far away or on the
    ground."""
    halves = [a for a in agents if a.position is Position.SCRUM_HALF and distance(a.point, point) < 30]
    return halves[0] if halves else nearest(agents, point)
