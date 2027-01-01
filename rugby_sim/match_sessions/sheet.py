"""One side of a match as it is right now."""

from __future__ import annotations

from typing import List, NamedTuple, Optional, Sequence

from ..models.player import Player
from ..models.position import Position

SIDES = ("home", "away")


class Listed(NamedTuple):
    """Somebody on the field or on the bench."""

    player: Player
    position: Optional[Position]  # None on the bench
    condition: float  # 0 to 100
    form: int  # -2 to 2, like his mood
    mood: int
    rating: Optional[float] = None  # 1 to 10, None before the match and on the bench
    card: Optional[str] = None  # "yellow" for as long as he is in the sin bin, "red"
    back_in: Optional[int] = None  # minutes, from the sin bin
    off: bool = False  # after a card, or hurt with nobody left to come on
    leaving: bool = False  # somebody comes on for him as soon as the ball is dead


class Sheet(NamedTuple):
    lineup: List[Listed]
    bench: List[Listed]
    subs_used: int
    reserves: Sequence[Listed] = ()  # who could still be named for the match, before kick-off

    def at(self, position: Position) -> Optional[Listed]:
        return next((listed for listed in self.lineup if listed.position is position), None)

    def can_come_on(self, player: Player) -> bool:
        return any(listed.player is player for listed in (*self.bench, *self.reserves))

    def with_change(self, position: Position, player: Player) -> "Sheet":
        """While `player` waits to come on."""
        return Sheet([listed._replace(leaving=True) if listed.position is position else listed for listed in self.lineup],
                     [listed for listed in self.bench if listed.player is not player], self.subs_used + 1)

    def with_swap(self, one: Position, other: Position) -> "Sheet":
        new = {one: other, other: one}
        return self._replace(lineup=[listed._replace(position=new.get(listed.position, listed.position))
                                     for listed in self.lineup])
