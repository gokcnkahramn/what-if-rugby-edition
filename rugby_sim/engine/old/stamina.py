"""How tired the players of the Old Engine get."""

from __future__ import annotations

from typing import Dict, Tuple

from ...models.player import Player
from ...models.team import Team
from ..rules.fatigue import STAMINA_FLOOR, tires

# With these numbers an ordinary player ends a whole match around 62 and a
# badly unfit prop on the floor.
STAMINA_DECAY_PER_MINUTE = 0.52
STAMINA_RATE_MIN, STAMINA_RATE_MAX = 0.3, 2.2
# On top of that, for every carry, tackle or steal in a drive.
PHASE_INVOLVEMENT_STAMINA_COST = 0.4
# How much faster a side tires that rushes up all the time.
BLITZ_TIRES = 0.15


class Stamina:
    """Part of `MatchEngine`: every player's condition."""

    def _set_up_stamina(self, initial_condition: Dict[int, float]) -> None:
        self._initial_condition = initial_condition
        self._stamina: Dict[int, float] = {}  # by id(player)
        self._tires: Dict[tuple, Tuple[float, float]] = {}  # `_decay_stamina`

    def condition_for(self, player: Player) -> float:
        return self._stamina.get(id(player), 100.0)

    def _stamina_factor(self, player: Player) -> float:
        """The part of his abilities that tiredness leaves him."""
        return self._today(player)[1]

    def _tire(self, player: Player, by: float) -> None:
        self._stamina[id(player)] = max(STAMINA_FLOOR, self.condition_for(player) - by)
        self._on_the_day.pop(id(player), None)

    def _decay_stamina(self, team: Team, opponent: Team, minutes: int) -> None:
        """Playing for so many minutes, whatever a player does in them."""
        pressure = self._matchup_pressure_factor(team, opponent)
        for slot in self._active[team.name].values():
            key = (id(slot.player), slot.position)
            if key not in self._tires:
                self._tires[key] = tires(slot)
            running, contact = self._tires[key]
            rate = self._clamp(running * pressure + contact, STAMINA_RATE_MIN, STAMINA_RATE_MAX)
            self._tire(slot.player, STAMINA_DECAY_PER_MINUTE * rate * minutes)

    def _matchup_pressure_factor(self, team: Team, opponent: Team) -> float:
        """About 1: chasing a better attack is hard work, and so is a blitz."""
        gap = self._team_sub_rating(opponent, "attack") - self._team_sub_rating(team, "tackling")
        return 1.0 + self._clamp(gap / 100, -0.5, 0.5) * 0.2 + max(0.0, self._defensive_style(team)) * BLITZ_TIRES

    def _apply_phase_involvement_stamina(self, player: Player) -> None:
        """For the one who carried, tackled or stole the ball in this phase."""
        self._tire(player, PHASE_INVOLVEMENT_STAMINA_COST)

    def _team_fatigue_factor(self, team: Team) -> float:
        """0 for a fresh side, 1 for an exhausted one."""
        conditions = [self.condition_for(slot.player) for slot in self._active[team.name].values()]
        if not conditions:
            return 0.0
        return self._clamp((100.0 - sum(conditions) / len(conditions)) / 80.0, 0.0, 1.0)
