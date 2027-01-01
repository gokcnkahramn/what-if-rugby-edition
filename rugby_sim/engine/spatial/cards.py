"""Yellow and red cards."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..rules.match_day import SIN_BIN_MINUTES, STRAIGHT_RED
from .pitch import OTHER, Point, to_go
from .player_agent import PlayerAgent

if TYPE_CHECKING:
    from .simulation import SpatialSimulation

# How often a penalty costs a card as well: for a high tackle, and for anything
# else, where it is mostly the one too many close to the own line.
HIGH_TACKLE_CARD, CARD = 0.13, 0.022
CLOSE_TO_THE_LINE, CLOSE_M = 3.0, 12


def maybe_shown(sim: SpatialSimulation, culprit: PlayerAgent, point: Point, high: bool) -> bool:
    """After a penalty. True if there was one."""
    chance = HIGH_TACKLE_CARD if high else CARD
    if to_go(OTHER[culprit.team_side], point[0]) < CLOSE_M:
        chance *= CLOSE_TO_THE_LINE
    if sim.rng.random() >= chance:
        return False
    show(sim, culprit)
    return True


def show(sim: SpatialSimulation, agent: PlayerAgent) -> None:
    """A second yellow card in the same match is a red one."""
    state, side = sim.state, agent.team_side
    straight_red = sim.rng.random() < STRAIGHT_RED
    second = not straight_red and any(c["player"] == agent.player.name and c["team"] == side for c in state.cards)
    colour = "red" if straight_red or second else "yellow"
    sim.box.note(agent, **{f"{colour}_cards": 1})
    sim.day.lifts(side, -1)
    state.cards.append({
        "clock": state.clock_seconds, "minute": state.minute, "team": side, "player": agent.player.name,
        "card_type": colour, "escalated_second_yellow": second,
    })
    sim.story.tell("second_yellow_card" if second else f"{colour}_card", side, agent)
    sim.personnel.leaves_for_a_card(agent, back_at=None if colour == "red" else state.time + SIN_BIN_MINUTES * 60)
