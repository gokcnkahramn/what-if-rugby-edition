"""Kicks at goal, in both engines: who takes them, and when a side goes for a drop
goal."""

from __future__ import annotations

import random
from typing import Any, Iterable

from ...models.player import Player
from ...models.position import CATEGORY_POSITION_GROUPS

# How often a side with the posts in reach tries a drop goal, per ruck. Somebody does
# in every eighth match or so, half of the time because the end is close and three
# points are what it takes. A manager who likes them sees about one a match.
DROP_GOAL, DROP_GOAL_NEEDED, DROP_GOAL_LIKED = 0.0015, 0.1, 0.05
LATE_MINUTE, DROP_GOAL_POINTS = 70, 3


def pick_kicker(on_field: Iterable[Any], rng: random.Random) -> Player:
    """Picked for a whole match, among those who kick: mostly the best of them,
    but some squads have a second one who is as good on the day. `on_field` is
    everybody, each with a `position` and a `player`."""
    on_field = list(on_field)
    kicks = [m for m in on_field if m.position in CATEGORY_POSITION_GROUPS["kicking"]] or on_field
    best = sorted(kicks, key=lambda m: m.player.attributes.goal_kicking, reverse=True)[:3]
    return rng.choices(best, weights=[max(m.player.attributes.goal_kicking, 1.0) ** 2 for m in best], k=1)[0].player


def tries_a_drop_goal(minute: float, lead: int, liked: bool) -> float:
    """The chance of it. `liked`: the manager prefers this kick."""
    if minute >= LATE_MINUTE and -DROP_GOAL_POINTS <= lead <= 0:
        return DROP_GOAL_NEEDED
    return DROP_GOAL_LIKED if liked else DROP_GOAL


def drops_it_over(skill: float) -> float:
    """The chance that somebody with this ability gets one between the posts."""
    return max(0.15, min(0.85, 0.55 + (skill - 60) / 120))
