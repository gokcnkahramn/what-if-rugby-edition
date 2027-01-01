"""What a player's abilities are worth in the Old Engine right now: his form, the
run of play (`rules/form.py`) and how tired he is.
"""

from __future__ import annotations

from typing import Tuple

from ...models.player import Player
from ...models.team import Team
from ..rules.fatigue import left_of_him


class FormAndMomentum:
    """Part of `MatchEngine`: form, momentum and what they make of an ability."""

    def form_level_for(self, player: Player) -> int:
        """-2 to 2, for the arrow next to his name. 0 is an ordinary day."""
        return self._mood.form(player)

    def momentum_level_for(self, player: Player, team: Team) -> int:
        """-2 to 2, his own and his team's together, for the smiley."""
        return self._mood.shown_momentum(player, team.name, self._minute)

    def _today(self, player: Player) -> Tuple[float, float]:
        """What form and momentum add to his abilities, and the part of them
        that tiredness leaves him. Kept until the next drive or until
        something happens to him."""
        key = id(player)
        if key not in self._on_the_day:
            self._on_the_day[key] = self._mood.worth(player, self._minute), left_of_him(self.condition_for(player))
        return self._on_the_day[key]

    def _form_adjusted(self, player: Player, ability: float) -> float:
        """An ability on the day. Who is picked for a job, like the kicker or
        the jumper, never depends on this, only how well he does it."""
        return self._clamp(ability + self._today(player)[0], 1, 100)

    def _player_skill(self, player: Player, main: float, other: float) -> float:
        """How good he is at something that takes two abilities. The day counts
        for the first."""
        return (self._form_adjusted(player, main) + other) / 2

    def _team_momentum_level(self, team: Team) -> int:
        return self._mood.momentum(team.name, self._minute)

    def _bump_team_momentum(self, team: Team, step: int) -> None:
        self._mood.move(team.name, step, self._minute)

    def _bump_player_momentum(self, player: Player, step: int) -> None:
        self._mood.move(id(player), step, self._minute)
        self._on_the_day.pop(id(player), None)
