"""When fresh legs come on, in both engines: when a manager has planned it, or when his
assistant thinks it is time.

International sides use nearly all of their eight replacements: the front row
soon after half-time, the rest of the pack and the scrum-half around the hour,
the backs last.
"""

from __future__ import annotations

import random
from typing import Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Tuple

from ...models.player import Player
from ...models.position import Position
from ...models.team import Lineup

_USUAL_MINUTE = {
    Position.LOOSEHEAD_PROP: 51, Position.TIGHTHEAD_PROP: 51, Position.HOOKER: 53,
    Position.LOCK_1: 58, Position.LOCK_2: 58,
    Position.BLINDSIDE_FLANKER: 60, Position.OPENSIDE_FLANKER: 60, Position.NUMBER_8: 62,
    Position.SCRUM_HALF: 61,
}
_USUAL_MINUTE_OF_A_BACK = 67
_EARLIER_OR_LATER = 7
_STAYS_ON_THE_BENCH = 0.1
# Below this `Player.familiarity` somebody only comes on for an injury.
_AT_HOME = 0.9

# Who plays where, and what he is still good for.
OnField = Mapping[Position, Tuple[Player, float]]
Due = Optional[Tuple[Position, Player]]  # where, and who comes on


class PlannedChange(NamedTuple):
    """Whoever has this seat on the bench comes on, where and when."""

    seat: int  # from 0
    position: Position
    minute: int


def usual_changes(lineup: Lineup) -> List[PlannedChange]:
    """What an assistant would plan: everybody at his usual minute, for the weakest of those
    whose job he can do."""
    changes, starters = [], {position: slot.fit_rating for position, slot in lineup.starters.items()}
    for seat, player in enumerate(lineup.bench):
        at_home = _where_at_home(player, starters)
        if at_home:
            position = min(at_home, key=starters.get)
            del starters[position]
            changes.append(PlannedChange(seat, position, _usual_minute(player)))
    return changes


def _usual_minute(player: Player) -> int:
    return _USUAL_MINUTE.get(player.natural_position, _USUAL_MINUTE_OF_A_BACK)


def _where_at_home(player: Player, positions: Iterable[Position]) -> List[Position]:
    return [position for position in positions if player.familiarity(position) >= _AT_HOME]


class Coach:
    """Who thinks about the replacements of one side."""

    def __init__(self, bench: Iterable[Player], rng: random.Random):
        self._bench = list(bench)  # at kick-off
        self._assistant = BenchPlan(self._bench, rng)
        self._planned: List[Tuple[int, Position, Player]] = []

    def plan(self, changes: Sequence[PlannedChange]) -> None:
        """What his manager wants, instead of all he has planned before."""
        self._planned = sorted(((minute, position, self._bench[seat]) for seat, position, minute in changes), key=lambda change: change[0])

    def due(self, minute: float, bench: Iterable[Player], on_field: OnField, is_managed: bool) -> Due:
        """The next change to make now, if any. `bench`: who still sits there. `is_managed`:
        nobody comes on but by his manager's plan."""
        planned = self._due_by_plan(minute, bench, on_field)
        return planned if planned or is_managed else self._assistant.due(minute, bench, on_field)

    def _due_by_plan(self, minute: float, bench: Iterable[Player], on_field: OnField) -> Due:
        """Nobody goes off who has only just come on, for an injury perhaps."""
        waiting, came_on = {id(player) for player in bench}, {id(player) for player in self._bench}
        for when, position, player in self._planned:
            if when <= minute and id(player) in waiting and position in on_field and id(on_field[position][0]) not in came_on:
                return position, player
        return None


class BenchPlan:
    """The minute at which an assistant means to bring on each of the reserves."""

    def __init__(self, bench: Iterable[Player], rng: random.Random):
        self._reserves: Dict[int, float] = {}
        for player in bench:
            minute = _usual_minute(player) + rng.randint(-_EARLIER_OR_LATER, _EARLIER_OR_LATER)
            self._reserves[id(player)] = float("inf") if rng.random() < _STAYS_ON_THE_BENCH else minute

    def due(self, minute: float, bench: Iterable[Player], on_field: OnField) -> Due:
        starters = {position: today for position, (player, today) in on_field.items()
                    if id(player) not in self._reserves}
        for player in bench:
            if minute < self._reserves.get(id(player), float("inf")):
                continue
            at_home = _where_at_home(player, starters)
            if at_home:
                return min(at_home, key=starters.get), player
        return None
