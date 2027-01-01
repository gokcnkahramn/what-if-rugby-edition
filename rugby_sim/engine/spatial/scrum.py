"""Scrums. Who wins one is up to `rules/set_pieces.py`, as in the Old Engine."""

from __future__ import annotations

from typing import TYPE_CHECKING, List

from ...models.position import FORWARDS, Position
from ..rules.set_pieces import scrum_chances, scrum_strength
from . import attack, penalties, scoring, shapes
from .movement import TIRES_PER_CONTACT, move_everybody, tire
from .phase import WALK, Phase, Places
from .pitch import OTHER, Point, ahead, room, to_go
from .player_agent import PlayerAgent

if TYPE_CHECKING:
    from .simulation import SpatialSimulation

LASTS_S = (5.0, 9.0)
# How often an ordinary number 8 scores straight from a scrum close to the line.
PUSHOVER_TRY, CLOSE_M = 0.06, 7


class Scrum(Phase):
    def __init__(self, side: str, mark: Point):
        """`side` puts the ball in."""
        self.side = side
        self.mark = mark
        self.going = 1 if room(mark[1], 1) > room(mark[1], -1) else -1
        self._over_at = 0.0
        self._outcome = "won"
        self._push_ms = 0.0
        self._pushed = 0.0

    def places(self, sim: SpatialSimulation) -> Places:
        self.own = shapes.scrum(self.side, self.mark, self.going, sim.state.playing(self.side), sim.plans[self.side])
        self.other = shapes.scrum(OTHER[self.side], self.mark, self.going, sim.state.playing(OTHER[self.side]), sim.plans[OTHER[self.side]], self.own.places)
        return {**self.own.places, **self.other.places}

    def begin(self, sim: SpatialSimulation) -> None:
        for agent, point in self.places(sim).items():
            agent.go(point, WALK)
            if agent.position in FORWARDS:
                agent.bound = True
                tire(agent, 2 * TIRES_PER_CONTACT)
        sim.state.possession = self.side
        sim.state.ball.lies_at(self.mark)
        chances = scrum_chances(self._strength(sim, self.side), self._strength(sim, OTHER[self.side]))
        self._outcome = chances.draw(sim.rng)
        won = self._outcome in ("won", "penalty_won")
        sim.box.note_side(self.side, scrums_contested=1, scrums_won=1 if won else 0)
        seconds = sim.rng.uniform(*LASTS_S)
        self._over_at = sim.state.time + seconds
        self._push_ms = sim.rng.uniform(0.0, 1.5) / seconds * (1 if won else -1)

    def _strength(self, sim: SpatialSimulation, side: str) -> float:
        return scrum_strength(sim.state.playing(side), sim.day.ability)

    def step(self, sim: SpatialSimulation, dt: float) -> None:
        pushed = self._push_ms * dt
        self._pushed += pushed
        for agent in sim.state.agents:
            if agent.bound and agent.target is not None:
                agent.target = ahead(self.side, agent.target[0], pushed), agent.target[1]
        sim.state.ball.lies_at((ahead(self.side, self.mark[0], self._pushed - 1.0), self.mark[1]))
        move_everybody(sim.state, dt)
        if sim.state.time >= self._over_at:
            self._is_over(sim)

    def _is_over(self, sim: SpatialSimulation) -> None:
        for agent in sim.state.agents:
            agent.bound = False
        side, other, outcome = self.side, OTHER[self.side], self._outcome
        sim.personnel.maybe_hurt([a for a in sim.state.agents if a.on_field and a.position in FORWARDS], "scrum")
        if outcome == "penalty_won":
            penalties.award(sim, _prop(sim, other), "scrum", self.mark)
        elif outcome == "penalty_conceded":
            penalties.award(sim, _prop(sim, side), "scrum", self.mark)
        elif outcome == "lost":
            winners, losers = _front_row(sim, other), _front_row(sim, side)
            sim.box.lost_the_ball(side, won_by=winners[0] if winners else None)
            how = f" by {winners[0].player.name}" if winners else ""
            how += f" - {losers[-1].player.name} outscrummaged" if losers else ""
            sim.story.tell("scrum_lost", other, winners[0] if winners else None, how=how)
            sim.next.picks_up(attack.plays_it(sim.state.playing(other), self.mark))
        else:
            self._comes_out(sim)

    def _comes_out(self, sim: SpatialSimulation) -> None:
        side, rng = self.side, sim.rng
        eight = next((a for a in sim.state.playing(side) if a.position is Position.NUMBER_8), None)
        if eight is not None and to_go(side, self.mark[0]) < CLOSE_M:
            skill = sim.day.ability(eight, (eight.player.attributes.strength + eight.player.attributes.game_intelligence) / 2)
            if rng.random() < PUSHOVER_TRY * max(0.3, 1 + (skill - 60) / 40):
                eight.x = ahead(side, eight.x, to_go(side, eight.x) + 0.5)
                sim.has_the_ball(eight)
                sim.box.carried(eight, self.mark[0], eight.x)
                scoring.score_try(sim, eight, told_as="scrum")
                return
        half = attack.plays_it(sim.state.playing(side), self.mark)
        half.x, half.y = ahead(side, self.mark[0], -3.2), self.mark[1]
        sim.has_the_ball(half)
        play = attack.choose_play(sim, half, self.going, "scrum")
        if play.name == "pick_and_go" and eight is not None:
            sim.has_the_ball(eight)
        sim.next.open_play(side, self.going, play, self.own.places, self.other)


def _prop(sim: SpatialSimulation, side: str) -> PlayerAgent:
    """Who gives a scrum penalty away."""
    front_row = _front_row(sim, side) or sim.state.playing(side)
    return sim.rng.choice(front_row)


def _front_row(sim: SpatialSimulation, side: str) -> List[PlayerAgent]:
    """The props, the best scrummager first."""
    props = (Position.LOOSEHEAD_PROP, Position.TIGHTHEAD_PROP)
    return sorted((a for a in sim.state.playing(side) if a.position in props), key=lambda a: -a.player.attributes.scrummaging)
