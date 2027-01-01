"""The team as its manager wants it, from match to match.

It stays as he left it. For somebody who is out the best of the others plays, and when he is
back he gets his place again, unless the manager has given it to somebody else since.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Union

from ..data.sources.auto_draft import auto_draft_lineup, leader
from ..engine.rules.replacements import PlannedChange
from ..models.player import Player
from ..models.position import Position
from ..models.team import Lineup, SquadSlot

# A shirt from 1 to 15, or a seat on the bench by its number, from 0.
Place = Union[Position, int]
SEATS = 8


def _places(lineup: Lineup) -> Dict[Place, Player]:
    return {**{position: slot.player for position, slot in lineup.starters.items()}, **dict(enumerate(lineup.bench))}


class TeamSheet:
    """Whose place is whose, by `Player.key`: after a restart everybody is a new object.
    Without a `lineup` it begins with the best one on the day of the first match."""

    def __init__(self, lineup: Optional[Lineup] = None):
        lineup = lineup or Lineup()
        self._regulars: Dict[Place, str] = {place: player.key for place, player in _places(lineup).items()}
        self._captain: Optional[str] = lineup.captain and lineup.captain.key
        # The changes that are planned for every match. They belong to the seats.
        self.plan: List[PlannedChange] = []

    def lineup_from(self, pool: List[Player], condition: Optional[Dict[int, float]] = None) -> Lineup:
        """`pool`: everybody who can play. `condition`: as in `auto_draft_lineup`."""
        here = {player.key: player for player in pool}
        regulars = {place: here[key] for place, key in self._regulars.items() if key in here}
        shirts = {place: SquadSlot(place, player) for place, player in regulars.items() if isinstance(place, Position)}
        starters = auto_draft_lineup(pool, bench_size=0, condition=condition, keep=Lineup(shirts)).starters
        playing = {slot.player.key for slot in starters.values()}
        seats = {place: player for place, player in regulars.items() if isinstance(place, int) and player.key not in playing}

        everybody = auto_draft_lineup(pool, condition=condition, keep=Lineup(starters, list(seats.values())))
        kept = {id(player) for player in seats.values()}
        new = [player for player in everybody.bench if id(player) not in kept]
        bench = [seats[seat] if seat in seats else new.pop(0) for seat in range(SEATS) if seat in seats or new]
        return Lineup(starters, bench, here[self._captain] if self._captain in playing else leader(starters))

    def learn(self, proposed: Lineup, played: Lineup) -> None:
        """`proposed`: what `lineup_from` has made for a match, `played`: how its manager has
        sent it out. Only what he has changed says something about what he wants."""
        before = _places(proposed)
        for place, player in _places(played).items():
            if place not in self._regulars or before.get(place) is not player:
                self._regulars[place] = player.key
        if played.captain and (self._captain is None or played.captain is not proposed.captain):
            self._captain = played.captain.key
