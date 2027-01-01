"""What a player's abilities are worth in the Spatial Engine right now."""

from __future__ import annotations

import random
from typing import Iterable, Optional

from ...models.player import Player
from ..rules.fatigue import left_of_him
from ..rules.form import MOMENTUM_RATING_DELTA, Mood
from ..rules.match_day import HOME_ADVANTAGE
from .match_state import SpatialMatchState
from .player_agent import PlayerAgent


class OnTheDay:
    """Form, momentum, tiredness and playing at home. Like in the Old Engine
    they only count for how well somebody does something, never for who does it."""

    def __init__(self, state: SpatialMatchState, players: Iterable[Player], rng: random.Random, at_home: Optional[str],
                 mood: Optional[Mood] = None):
        """`at_home`: the side that is really at home, None at a neutral venue. `mood`:
        everybody's form, if it is known already."""
        self._state = state
        self._at_home = at_home
        self._mood = mood or Mood()
        for player in players:
            self._mood.arrives(player, rng)

    @property
    def _minute(self) -> float:
        return self._state.time / 60

    def ability(self, agent: PlayerAgent, value: float) -> float:
        """One of his abilities, 0 to 100, as it is now."""
        side = agent.team_side
        better = self._mood.worth(agent.player, self._minute) + self._mood.momentum(side, self._minute) * MOMENTUM_RATING_DELTA
        if side == self._at_home:
            better += HOME_ADVANTAGE
        return max(1.0, min(100.0, value + better)) * left_of_him(agent.stamina)

    def rating(self, agent: PlayerAgent, category: str) -> float:
        """The same for one of `Player.sub_ratings`: what he brings in the
        position he plays now."""
        return self.ability(agent, agent.slot.sub_ratings[category])

    def side_rating(self, side: str, category: str) -> float:
        """The average of those on the field."""
        playing = self._state.playing(side)
        return sum(self.rating(a, category) for a in playing) / len(playing) if playing else 50.0

    # -- form and momentum, for the arrows and smileys and for what moves them --

    def form(self, player: Player) -> int:
        return self._mood.form(player)

    def shown_momentum(self, player: Player, side: str) -> int:
        return self._mood.shown_momentum(player, side, self._minute)

    def lifts(self, side: str, step: int) -> None:
        """Something moves the momentum of a side, up or down."""
        self._mood.move(side, step, self._minute)

    def lifts_player(self, player: Player, step: int) -> None:
        self._mood.move(id(player), step, self._minute)
