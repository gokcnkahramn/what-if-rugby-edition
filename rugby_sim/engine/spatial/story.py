"""The commentary of a Spatial Engine match, in the words and the shape of the Old
Engine's: the same reports and tables show both."""

from __future__ import annotations

import random
from typing import List, Optional

from ..commentary import CommentaryEvent
from ..phrases import Narrator
from ..rules.zones import SIDES as LEFT_TO_RIGHT, ZONES
from .match_state import SpatialMatchState
from .pitch import OTHER, zone_number
from .player_agent import PlayerAgent


class Story:
    def __init__(self, state: SpatialMatchState, rng: random.Random):
        self.events: List[CommentaryEvent] = []
        self._state = state
        self._narrator = Narrator(rng)
        self._names = {"home": state.home_name, "away": state.away_name}

    def tell(self, kind: str, side: str, player: Optional[PlayerAgent] = None, opponent: Optional[PlayerAgent] = None,
             **details: object) -> None:
        """A line about `side`. `kind`: one of the kinds of `phrases.py`."""
        text = self._narrator.says(
            kind, team=self._names[side], other=self._names[OTHER[side]],
            player=player.player.name if player else "", opponent=opponent.player.name if opponent else "", **details)
        self._add(kind, text, self._names[side], player)

    def penalty(self, side: str, culprit: PlayerAgent, committed_in: str) -> None:
        self.tell("penalty", side, culprit, reason=self._narrator.offence(committed_in))

    def announce(self, kind: str, text: str, team: str = "") -> None:
        """A line about both sides."""
        self._add(kind, text, team)

    def _add(self, kind: str, text: str, team: str, player: Optional[PlayerAgent] = None) -> None:
        state = self._state
        self.events.append(CommentaryEvent(
            minute=state.minute, team=team, text=text, kind=kind, second=round(state.time, 1),
            player=player.player.name if player else None, score_home=state.score_home, score_away=state.score_away,
            zone=ZONES[zone_number("home", state.ball.x)].value, side=_side(state.ball.y),
        ))


def _side(y: float) -> str:
    return LEFT_TO_RIGHT[0 if y < 23 else 2 if y > 47 else 1].value
