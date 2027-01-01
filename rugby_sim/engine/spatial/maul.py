"""Mauls: mostly the pack behind a lineout it has won, sometimes somebody who is
held up in a tackle."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...models.position import FORWARDS, Position
from . import attack, penalties, scoring, shapes
from .movement import TIRES_PER_CONTACT, move_everybody, tire
from .phase import RUN, WALK, Phase
from .pitch import OTHER, Point, ahead, between, distance, to_go

if TYPE_CHECKING:
    from .simulation import SpatialSimulation

LASTS_S = (4.0, 9.0)
JOIN, JOIN_WITHIN_M = 7, 12
# How fast it moves between equal packs, and how much more for each point of
# strength. One that nobody can stop goes at walking speed.
SPEED_MS, SPREAD_MS, PER_POINT, FASTEST_MS = 0.40, 0.45, 0.02, 1.6
# How it ends if it doesn't get over the line.
HELD_UP, PENALTY_WON, PENALTY_CONCEDED = 0.09, 0.14, 0.04
# Even right at the line it is stopped now and then.
STOPPED_AT_THE_LINE = 0.35


class Maul(Phase):
    can_play_on = True

    def __init__(self, side: str, point: Point, going: int, after_a_lineout: bool):
        self.side = side
        self.point = point
        self.going = going
        self.after_a_lineout = after_a_lineout
        self._over_at = 0.0
        self._speed = 0.0

    def begin(self, sim: SpatialSimulation) -> None:
        state, rng = sim.state, sim.rng
        sim.box.note_side(self.side, mauls=1)
        packs = {}
        for side, back in ((self.side, -0.7), (OTHER[self.side], 0.7)):
            pack = sorted((a for a in state.playing(side) if a.position in FORWARDS and distance(a.point, self.point) < JOIN_WITHIN_M),
                          key=lambda a: distance(a.point, self.point))[:JOIN]
            packs[side] = pack
            for i, agent in enumerate(pack):
                row, column = divmod(i, 3)
                agent.go((ahead(self.side, self.point[0], back * (1 + row)), self.point[1] + (column - 1) * 0.8), RUN)
                agent.bound = True
                tire(agent, 2 * TIRES_PER_CONTACT)
        strength = {side: _strength(sim, pack) for side, pack in packs.items()}
        better = strength[self.side] - strength[OTHER[self.side]]
        self._speed = between(rng.gauss(SPEED_MS + better * PER_POINT, SPREAD_MS), 0.0, FASTEST_MS)
        self._over_at = state.time + rng.uniform(*LASTS_S)
        self._others_line_up(sim)
        if self.after_a_lineout:
            sim.story.tell("maul", self.side)

    def _others_line_up(self, sim: SpatialSimulation) -> None:
        free = {side: [a for a in sim.state.playing(side) if not a.bound] for side in (self.side, OTHER[self.side])}
        self.lines_up = shapes.attack_at_a_ruck(self.side, self.point, self.going, free[self.side], sim.plans[self.side])
        self.against = shapes.defence_line(OTHER[self.side], self.point, self.going, free[OTHER[self.side]], sim.plans[OTHER[self.side]],
                                           back=4.0, nobody_within=2.0)
        for places in (self.lines_up, self.against.places):
            for agent, point in places.items():
                agent.go(point, RUN)

    def step(self, sim: SpatialSimulation, dt: float) -> None:
        metres = self._speed * dt
        self.point = ahead(self.side, self.point[0], metres), self.point[1]
        for agent in sim.state.agents:
            if agent.bound and agent.target is not None:
                agent.go((ahead(self.side, agent.target[0], metres), agent.target[1]), WALK * 2)
        sim.state.ball.lies_at((ahead(self.side, self.point[0], -1.5), self.point[1]))
        move_everybody(sim.state, dt)
        if to_go(self.side, self.point[0]) <= 0.5:
            self._at_the_line(sim)
        elif sim.state.time >= self._over_at:
            self._is_over(sim)

    def _at_the_line(self, sim: SpatialSimulation) -> None:
        pack = [a for a in sim.state.playing(self.side) if a.bound]
        if not pack or sim.rng.random() < STOPPED_AT_THE_LINE:
            self._is_over(sim)
            return
        scorer = next((a for a in pack if a.position is Position.HOOKER), pack[-1])
        self._break_up(sim)
        scorer.x, scorer.y = ahead(self.side, self.point[0], 1.0), self.point[1]
        sim.has_the_ball(scorer)
        scoring.score_try(sim, scorer, told_as="maul")

    def _is_over(self, sim: SpatialSimulation) -> None:
        side, other, rng = self.side, OTHER[self.side], sim.rng
        packs = {s: [a for a in sim.state.playing(s) if a.bound] or sim.state.playing(s) for s in (side, other)}
        self._break_up(sim)
        sim.personnel.maybe_hurt(packs[side] + packs[other], "maul")
        roll = rng.random()
        if roll < HELD_UP:
            sim.box.lost_the_ball(side)
            sim.story.tell("held", side)
            sim.next.scrum(other, self.point)
        elif roll < HELD_UP + PENALTY_WON * penalties.indiscipline(sim, other):
            penalties.award(sim, rng.choice(packs[other]), "defence", self.point)
            if sim.phase is self:
                self._comes_out(sim)
        elif roll > 1 - PENALTY_CONCEDED * penalties.indiscipline(sim, side):
            penalties.award(sim, rng.choice(packs[side]), "attack", self.point)
        else:
            self._comes_out(sim)

    def _comes_out(self, sim: SpatialSimulation) -> None:
        side = self.side
        half = attack.plays_it(sim.state.playing(side), self.point)
        half.x, half.y = ahead(side, self.point[0], -2.5), self.point[1]
        sim.has_the_ball(half)
        play = attack.choose_play(sim, half, self.going, "ruck")
        sim.next.open_play(side, self.going, play._replace(name="snipe") if play.name == "pick_and_go" else play,
                           self.lines_up, self.against)

    def _break_up(self, sim: SpatialSimulation) -> None:
        for agent in sim.state.agents:
            if agent.bound:
                agent.bound, agent.down_until = False, sim.state.time + 0.5


def _strength(sim: SpatialSimulation, pack: list) -> float:
    if not pack:
        return 0.0
    strongest = [sim.day.ability(a, a.player.attributes.strength) for a in pack]
    return sum(strongest) / len(strongest) * min(1.0, len(pack) / 6)
