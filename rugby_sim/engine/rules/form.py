"""A player's day and the run of play, the same for both engines.

Form is rolled once for everybody in the squad and stays all match: some have a
good day, some a bad one, most an ordinary one. Momentum is moved by what
happens, for a player or for a whole side, and wears off by the clock whatever
happens next, so no run of play feeds itself.

Both only count for how well somebody does something, never for who is picked
to do it.
"""

from __future__ import annotations

import random
from typing import Dict, Hashable, Tuple

from ...models.player import Player

PLAYER_FORM_LEVELS = MOMENTUM_LEVELS = (-2, -1, 0, 1, 2)
PLAYER_FORM_WEIGHTS = (5, 20, 50, 20, 5)
# Points of ability for every step. Momentum comes on top of form.
PLAYER_FORM_RATING_DELTA = 4
MOMENTUM_RATING_DELTA = 2
# After so many minutes momentum is one step nearer to 0.
MOMENTUM_DECAY_WINDOW_MINUTES = 10


def roll_level(rng: random.Random) -> int:
    return rng.choices(PLAYER_FORM_LEVELS, weights=PLAYER_FORM_WEIGHTS, k=1)[0]


class Mood:
    """Form and momentum of everybody in one match."""

    def __init__(self) -> None:
        self._form: Dict[int, int] = {}
        # Of a player, by his id, or of a side, by whatever it is called: the
        # level, and the minute since when it has had it.
        self._momentum: Dict[Hashable, Tuple[int, float]] = {}

    def arrives(self, player: Player, rng: random.Random) -> None:
        """Rolls his form, and the mood he comes in. Not again if that was done
        before the match, to show it to the manager."""
        if id(player) in self._form:
            return
        self._form[id(player)] = roll_level(rng)
        self._momentum[id(player)] = roll_level(rng), 0.0

    def form(self, player: Player) -> int:
        return self._form.get(id(player), 0)

    def momentum(self, whose: Hashable, minute: float) -> int:
        """`whose`: a player's id, or a side."""
        return self._worn_off(whose, minute)[0]

    def _worn_off(self, whose: Hashable, minute: float) -> Tuple[int, float]:
        """How it is now, and since when. Looking at it changes nothing: how often a
        match is looked at must not count for it."""
        level, since = self._momentum.get(whose, (0, 0.0))
        steps = int((minute - since) // MOMENTUM_DECAY_WINDOW_MINUTES)
        if steps >= abs(level):
            return 0, minute
        return level - steps if level > 0 else level + steps, since + steps * MOMENTUM_DECAY_WINDOW_MINUTES

    def move(self, whose: Hashable, step: int, minute: float) -> None:
        """One event, one step, never beyond the ends of the scale."""
        level, since = self._worn_off(whose, minute)
        self._momentum[whose] = max(MOMENTUM_LEVELS[0], min(MOMENTUM_LEVELS[-1], level + step)), since

    def shown_momentum(self, player: Player, side: Hashable, minute: float) -> int:
        """-2 to 2, a player's own and his side's together, for the smiley."""
        both = self.momentum(id(player), minute) + self.momentum(side, minute)
        return max(MOMENTUM_LEVELS[0], min(MOMENTUM_LEVELS[-1], both))

    def worth(self, player: Player, minute: float) -> float:
        """What his day adds to a player's abilities."""
        return self.form(player) * PLAYER_FORM_RATING_DELTA + self.momentum(id(player), minute) * MOMENTUM_RATING_DELTA
