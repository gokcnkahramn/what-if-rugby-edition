"""Tiredness, the same for both engines. Condition goes from 100 at kick-off, or
less for somebody who played days ago (`tournament/tiredness.py`), down to
`STAMINA_FLOOR`."""

from __future__ import annotations

from typing import Dict, Tuple

from ...models.position import POSITION_PROFILES, Position
from ...models.team import SquadSlot

STAMINA_FLOOR = 20.0
# What condition 0 leaves of a player's abilities; condition 100 leaves all.
STAMINA_MIN_FACTOR = 0.7


def left_of_him(condition: float) -> float:
    """The part of his abilities that tiredness leaves a player."""
    return STAMINA_MIN_FACTOR + (1.0 - STAMINA_MIN_FACTOR) * max(0.0, min(1.0, condition / 100))


def _physical_part(position: Position) -> float:
    """How much of what a position asks for is strength, fitness and
    scrummaging: nothing for most backs, 0.8 for a tighthead prop."""
    profile = POSITION_PROFILES[position]
    return sum(profile.get(ability, 0.0) for ability in ("fitness", "strength", "scrummaging")) / sum(profile.values())


_PHYSICAL_PART: Dict[Position, float] = {position: _physical_part(position) for position in Position}


def tires(slot: SquadSlot) -> Tuple[float, float]:
    """How fast a player tires in his position, about 1 in all. The first part
    grows with the pressure he is under: his fitness and how physical the
    position is. The second doesn't: the weight he carries around and how much
    he sprints."""
    abilities = slot.player.attributes
    running = (1.5 - abilities.fitness / 100) * (0.85 + _PHYSICAL_PART[slot.position] * 0.35)
    return running, (abilities.strength - 50) / 100 * 0.15 + (abilities.pace - 50) / 100 * 0.10
