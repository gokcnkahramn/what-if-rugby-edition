"""Yellow and red cards in the Old Engine."""

from __future__ import annotations

import math
from typing import Dict, List, Set, Tuple

from ...models.position import Position
from ...models.team import SquadSlot, Team
from ..rules.match_day import SIN_BIN_MINUTES, STRAIGHT_RED


class Cards:
    """Part of `MatchEngine`: who is sent off and what a missing player costs."""

    def _set_up_cards(self) -> None:
        teams = (self.home.name, self.away.name)
        self._carded: Dict[str, List[int]] = {team: [] for team in teams}  # when they are over
        # id(player) of everybody with a yellow card: a second one is a red.
        self._yellow_history: Dict[str, Set[int]] = {team: set() for team in teams}
        # Position -> who left it after a card, or hurt with nobody to come on, and the minute he
        # may return (never: infinity).
        self._off_field: Dict[str, Dict[Position, Tuple[SquadSlot, float]]] = {team: {} for team in teams}
        # The positions they left. A missing prop hurts the scrum more than the kicking
        # (`_team_sub_rating`).
        self._sent_off_positions: Dict[str, List[Position]] = {team: [] for team in teams}

    def _active_card_penalty(self, team: Team) -> float:
        """Multiplier applied to a team's ratings while a man down."""
        n_down = len(self._carded[team.name])
        if n_down <= 0:
            return 1.0
        return max(0.6, 1.0 - 0.15 * n_down)

    def _expire_cards(self, team: Team, minute: int) -> None:
        self._carded[team.name] = [m for m in self._carded[team.name] if m > minute]
        off = self._off_field[team.name]
        for position in [p for p, (_, back_at) in off.items() if back_at <= minute]:
            self._active[team.name][position] = off.pop(position)[0]

    def _leaves_the_field(self, team: Team, position: Position, back_at: float = math.inf) -> None:
        """Nobody takes his place until then."""
        self._off_field[team.name][position] = (self._active[team.name].pop(position), back_at)

    def _issue_card(self, team: Team) -> None:
        """Somebody is sent off. A second yellow in the same match is a red."""
        position, slot = self.rng.choice(list(self._active[team.name].items()))
        player = slot.player
        straight_red = self.rng.random() < STRAIGHT_RED
        second_yellow = not straight_red and id(player) in self._yellow_history[team.name]
        is_red = straight_red or second_yellow
        colour = "red" if is_red else "yellow"

        back_at = math.inf if is_red else self._minute + SIN_BIN_MINUTES
        self._carded[team.name].append(back_at)
        self._leaves_the_field(team, position, back_at)
        if is_red:
            self._sent_off_positions[team.name].append(position)
        else:
            self._yellow_history[team.name].add(id(player))
        self._bump_team_momentum(team, -1)

        self._note(team, player, **{f"{colour}_cards": 1})
        self.result.carded_players.append((team.name, player, colour))
        self.result.card_details.append({
            "minute": self._minute, "team": team.name, "player": player.name,
            "card_type": colour, "escalated_second_yellow": second_yellow,
        })
        self._tell("second_yellow_card" if second_yellow else f"{colour}_card", team, player)
