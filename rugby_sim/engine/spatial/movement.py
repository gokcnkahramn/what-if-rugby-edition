"""Moves everybody, and what it costs them."""

from __future__ import annotations

from ..rules.fatigue import STAMINA_FLOOR
from .match_state import SpatialMatchState
from .pitch import on_the_field
from .player_agent import PlayerAgent
from .steering import keep_apart, run

# With these a player who is on for all 80 minutes ends them as tired as in the Old
# Engine (`old/stamina.py`): in a season it decides who is fresh for the next match.
TIRES_PER_METRE = 0.0041
TIRES_PER_CONTACT = 0.1


def move_everybody(state: SpatialMatchState, dt: float) -> None:
    for agent in state.agents:
        metres = run(agent, dt)
        if metres and agent.on_field:
            tire(agent, metres * TIRES_PER_METRE * (0.5 + agent.effort))
    keep_apart(state.agents)
    for agent in state.agents:
        if agent.on_field:
            agent.x, agent.y = on_the_field(agent.point)


def tire(agent: PlayerAgent, by: float) -> None:
    agent.stamina = max(STAMINA_FLOOR, agent.stamina - by * agent.tires)
