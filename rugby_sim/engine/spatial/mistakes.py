"""Dropped balls, and what comes of them."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .pitch import OTHER, Point, distance, own_metres, to_go
from .player_agent import PlayerAgent
from .steering import nearest

if TYPE_CHECKING:
    from .simulation import SpatialSimulation

# The other side is on the ball at once and plays on, if somebody is this close.
PLAYS_ON, CLOSE_M = 0.45, 5.0


def clumsiness(sim: SpatialSimulation, agent: PlayerAgent) -> float:
    """How many times as often as an ordinary player he drops a ball."""
    attributes = agent.player.attributes
    hands = sim.day.ability(agent, (2 * attributes.handling + attributes.composure) / 3)
    return max(0.3, 1 + (58 - hands) / 40)


def knock_on(sim: SpatialSimulation, by: PlayerAgent, point: Point) -> None:
    side, other = by.team_side, OTHER[by.team_side]
    sim.box.lost_the_ball(side, dropped_by=by)
    sim.state.ball.lies_at(point)
    picks_up = nearest(sim.state.free(other), point)
    in_play = own_metres(other, point[0]) > 0 and to_go(other, point[0]) > 0
    if picks_up and in_play and distance(picks_up.point, point) < CLOSE_M and sim.rng.random() < PLAYS_ON:
        sim.story.tell("loose_ball", side, by)
        sim.next.picks_up(picks_up)
    else:
        sim.story.tell("knock_on", side, by)
        sim.next.scrum(other, point)
