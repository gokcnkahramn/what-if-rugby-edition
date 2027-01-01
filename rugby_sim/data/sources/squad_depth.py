"""Makes sure that a squad can name a match-day 23.

The matches on record can show a single hooker for a whole year (Portugal
2025). Whoever is missing comes from other players of the same union: those of
the year before, or its Wikipedia squad.
"""

from __future__ import annotations

from typing import Iterable, List, Sequence, Tuple

from ...models.player import Player
from ...models.position import Position
from .position_mapping import BACK_ROW, CENTRES, LOCKS, PROPS, WINGS

MATCH_DAY_SQUAD = 23

# How many players of each kind take part in a match, the bench included.
_NEEDED: Tuple[Tuple[Sequence[Position], int], ...] = (
    ((Position.HOOKER,), 2), (PROPS, 4), (LOCKS, 3), (BACK_ROW, 4),
    ((Position.SCRUM_HALF,), 2), ((Position.FLY_HALF,), 2), (CENTRES, 2), (WINGS, 2), ((Position.FULLBACK,), 1),
)


def lacks_depth(squad: Sequence[Player]) -> bool:
    return len(squad) < MATCH_DAY_SQUAD or any(_missing(squad, unit, needed) for unit, needed in _NEEDED)


def with_reserves(squad: Sequence[Player], reserves: Iterable[Player]) -> List[Player]:
    """The squad and as few of `reserves`, the best first, as it needs."""
    filled = list(squad)
    taken = {p.key for p in filled}
    left = sorted((p for p in reserves if p.key not in taken), key=lambda p: -p.best_rating)

    def call_up(player: Player) -> None:
        filled.append(player)
        left[:] = [p for p in left if p.key != player.key]

    for unit, needed in _NEEDED:
        at_home = [p for p in left if _plays_in(p, unit)]
        for player in at_home[:_missing(filled, unit, needed)]:
            call_up(player)
    while left and len(filled) < MATCH_DAY_SQUAD:
        call_up(left[0])
    return filled


def _missing(squad: Sequence[Player], unit: Sequence[Position], needed: int) -> int:
    return max(0, needed - sum(_plays_in(p, unit) for p in squad))


def _plays_in(player: Player, unit: Sequence[Position]) -> bool:
    return any(position in unit for position in player.positions)
