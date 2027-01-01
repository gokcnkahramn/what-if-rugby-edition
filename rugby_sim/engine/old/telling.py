"""Writes the commentary of the Old Engine."""

from __future__ import annotations

from typing import Optional

from ...models.player import Player
from ...models.team import Team
from ..commentary import CommentaryEvent


class Telling:
    """Part of `MatchEngine`: writes the commentary."""

    def _tell(self, kind: str, team: Team, player: Optional[Player] = None, opponent: Optional[Player] = None,
              points: int = 0, minute: Optional[int] = None, **details: object) -> None:
        """Adds a line about `team`, and `points` to its score."""
        result, home = self.result, team is self.home
        if points:
            result.score_home += points if home else 0
            result.score_away += 0 if home else points
            self._sync_score_diff_to_player_stats()
        text = self._narrator.says(
            kind, team=team.name, other=(self.away if home else self.home).name,
            player=player.name if player else "", opponent=opponent.name if opponent else "", **details,
        )
        self._add_line(self._event(kind, team.name, text, minute, player))

    def _add_line(self, line: CommentaryEvent) -> None:
        self.result.events.append(line)
        self.on_line(line)

    def _event(self, kind: str, team: str, text: str, minute: Optional[int] = None,
               player: Optional[Player] = None) -> CommentaryEvent:
        return CommentaryEvent(
            minute=self._minute if minute is None else minute, team=team, text=text, kind=kind,
            player=player.name if player else None, score_home=self.result.score_home, score_away=self.result.score_away,
            zone=self._zone.value, side=self._side.value,
        )
