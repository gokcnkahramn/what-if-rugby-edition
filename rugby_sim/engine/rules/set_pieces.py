"""Scrums and lineouts, the same for both engines: how strong a side is there
and what that does to the contest.

Only those who do the work count, each with his share of it and as far as he
knows the job (`Player.familiarity`): a wing in the front row hardly pushes. A
shirt nobody wears gives nothing, so a pack of seven is weaker.

`pack` is everybody on the field for one side, each with a `position` and a
`player`. `today(member, value)` is an ability with form and tiredness.
"""

from __future__ import annotations

import random
from typing import Any, Callable, Dict, Iterable, NamedTuple

from ...models.position import Position

Today = Callable[[Any, float], float]

# Share of the push. The front row carries the scrum, the tighthead most of all.
PUSH: Dict[Position, float] = {
    Position.TIGHTHEAD_PROP: 0.24, Position.LOOSEHEAD_PROP: 0.19, Position.HOOKER: 0.17,
    Position.LOCK_1: 0.13, Position.LOCK_2: 0.13,
    Position.BLINDSIDE_FLANKER: 0.05, Position.OPENSIDE_FLANKER: 0.04, Position.NUMBER_8: 0.05,
}
JUMPERS = frozenset({
    Position.LOCK_1, Position.LOCK_2, Position.BLINDSIDE_FLANKER, Position.OPENSIDE_FLANKER, Position.NUMBER_8,
})


class ScrumChances(NamedTuple):
    """For the side that puts the ball in; what is left is a clean win."""

    penalty_won: float
    penalty_conceded: float
    lost: float

    def draw(self, rng: random.Random) -> str:
        """The name of what happens, or "won"."""
        roll = rng.random()
        for name, chance in zip(self._fields, self):
            if roll < chance:
                return name
            roll -= chance
        return "won"


def scrum_strength(pack: Iterable[Any], today: Today) -> float:
    return sum(
        PUSH[m.position] * today(m, m.player.attributes.scrummaging) * m.player.familiarity(m.position)
        for m in pack if m.position in PUSH
    )


def jumping_strength(pack: Iterable[Any], today: Today) -> float:
    """The two best jumpers, because the other side doesn't know who it will be."""
    jumps = sorted((
        today(m, m.player.attributes.lineout_jumping) * m.player.familiarity(m.position)
        for m in pack if m.position in JUMPERS
    ), reverse=True)
    return sum(jumps[:2]) / 2


def own_throw_strength(pack: Iterable[Any], today: Today) -> float:
    """Half of it is the hooker's throw, half the jumpers."""
    pack = list(pack)
    throw = max((
        today(m, m.player.attributes.lineout_throwing) * m.player.familiarity(m.position)
        for m in pack if m.position is Position.HOOKER
    ), default=0.0)
    return (throw + jumping_strength(pack, today)) / 2


def scrum_chances(own: float, other: float) -> ScrumChances:
    """Between equal packs the side with the put-in keeps about nine balls in
    ten, and a quarter of all scrums end with a penalty."""
    edge = (own - other) / 100
    return ScrumChances(
        penalty_won=_between(0.13 + 0.8 * edge, 0.02, 0.45),
        penalty_conceded=_between(0.10 - 0.8 * edge, 0.02, 0.45),
        lost=_between(0.03 - 0.35 * edge, 0.005, 0.25),
    )


def lineout_lost_chance(own_throw: float, other_jumping: float) -> float:
    """Between equal sides one throw in eight goes to the other side."""
    return _between(0.12 - 0.6 * (own_throw - other_jumping) / 100, 0.03, 0.45)


def _between(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))
