"""Lineouts. Who wins one is up to `rules/set_pieces.py`, as in the Old Engine."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from ..rules.set_pieces import JUMPERS, jumping_strength, lineout_lost_chance, own_throw_strength
from . import attack, kicking, shapes
from .movement import move_everybody
from .phase import WALK, Phase, Places
from .pitch import OTHER, Point, ahead, nearer_touchline, to_go
from .player_agent import PlayerAgent

if TYPE_CHECKING:
    from .simulation import SpatialSimulation

THROWN_AFTER_S, COMES_DOWN_AFTER_S = (0.8, 2.0), 1.6
# How often the side that wins it sets a maul, and how often close to the line.
DRIVES, DRIVES_CLOSE, CLOSE_M = 0.17, 0.62, 13


class Lineout(Phase):
    def __init__(self, side: str, mark: Point):
        """`side` throws in."""
        self.side = side
        self.mark = mark[0], nearer_touchline(mark[1])
        self.going = 1 if self.mark[1] == 0 else -1
        self.jumper: Optional[PlayerAgent] = None
        self._lost = False
        self._thrown_at = 0.0

    def places(self, sim: SpatialSimulation) -> Places:
        self.own = shapes.lineout(self.side, self.mark, sim.state.playing(self.side), sim.plans[self.side])
        self.other = shapes.lineout(OTHER[self.side], self.mark, sim.state.playing(OTHER[self.side]), sim.plans[OTHER[self.side]], self.own.places)
        return {**self.own.places, **self.other.places}

    def begin(self, sim: SpatialSimulation) -> None:
        state, side, other = sim.state, self.side, OTHER[self.side]
        for agent, point in self.places(sim).items():
            agent.go(point, WALK)
        state.possession = side
        state.ball.lies_at(self.mark)
        self._thrown_at = state.time + sim.rng.uniform(*THROWN_AFTER_S)
        self._lost = sim.rng.random() < lineout_lost_chance(
            own_throw_strength(state.playing(side), sim.day.ability), jumping_strength(state.playing(other), sim.day.ability))
        sim.box.note_side(side, lineouts_contested=1, lineouts_won=0 if self._lost else 1)
        self.jumper = self._who_jumps(sim, other if self._lost else side)
        self._who_jumps_against(sim)

    def _who_jumps(self, sim: SpatialSimulation, side: str) -> PlayerAgent:
        """Mostly the best of those who can."""
        can = [a for a in sim.state.playing(side) if a.position in JUMPERS] or sim.state.playing(side)
        jumper = sim.rng.choices(can, [a.player.attributes.lineout_jumping ** 4 for a in can])[0]
        jumper.jumping = True
        return jumper

    def _who_jumps_against(self, sim: SpatialSimulation) -> None:
        self._who_jumps(sim, OTHER[self.jumper.team_side])

    def step(self, sim: SpatialSimulation, dt: float) -> None:
        now = sim.state.time
        if now >= self._thrown_at:
            sim.state.ball.flies(self.mark, self.jumper.point, min(1.0, (now - self._thrown_at) / COMES_DOWN_AFTER_S))
        move_everybody(sim.state, dt)
        if now >= self._thrown_at + COMES_DOWN_AFTER_S:
            for agent in sim.state.agents:
                agent.jumping = False
            self._is_over(sim)

    def _is_over(self, sim: SpatialSimulation) -> None:
        side, other, jumper = self.side, OTHER[self.side], self.jumper
        if self._lost:
            sim.box.lost_the_ball(side, won_by=jumper)
            sim.story.tell("lineout_lost", other, jumper)
            sim.next.picks_up(jumper)
            return
        point = jumper.point
        if sim.rng.random() < (DRIVES_CLOSE if to_go(side, point[0]) < CLOSE_M else DRIVES * (1 + 0.5 * sim.plans[side].attack_shape)):
            sim.next.maul(side, point, self.going, after_a_lineout=True)
            return
        half = attack.plays_it(sim.state.playing(side), point)
        half.x, half.y = ahead(side, point[0], -2.0), point[1]
        sim.has_the_ball(half)
        kick = kicking.at_a_ruck(sim, side, point)
        play = kicking.as_a_play(sim, half, kick) or attack.choose_play(sim, half, self.going, "lineout")
        if play.kick == "box_kick":
            kicking.kick(sim, half, "box_kick")
        else:
            sim.next.open_play(side, self.going, play, self.own.places, self.other)
