"""How a team of the Old Engine wants to play: what its manager chose, otherwise
what suits its line-up, and what score and clock make of it.
"""

from __future__ import annotations

from typing import Dict, Optional

from ...models.team import Team
from ..rules.matchups import favourite_pays, natural_plan, plan_pays, strengths
from ..rules.tactics import KICK_STYLE_BOOST, KICK_STYLE_CHOICES, OTHER_KICKS, TACTIC_CHOICES

# Nobody takes risks in the first minutes of a half.
CAREFUL_MINUTES, CAREFUL = 8, 0.6
# A lead of so many points at the end makes a side think of nothing else.
A_LOT = 14


class GamePlan:
    """Part of `MatchEngine`: both teams' tactics as numbers from -1 to 1."""

    def _set_up_game_plan(self, tactics: Dict[str, Dict[str, str]], favored_players: Dict[str, str]) -> None:
        self._favored_players: Dict[str, str] = dict(favored_players)
        self._plans: Dict[tuple, float] = {}  # worked out once for every drive
        self._tactics_override: Dict[str, Dict[str, float]] = {}
        self._kick_style_preference: Dict[str, str] = {}
        for team_name, axes in tactics.items():
            self.update_tactics(team_name, axes)

    def update_tactics(self, team_name: str, axes: Optional[Dict[str, str]]) -> None:
        """What the manager chooses, before the match or at any time during it:
        axis (`TACTIC_CHOICES`, or "kick_style") -> choice. Axes that are not
        mentioned stay as they are."""
        for axis, choice in (axes or {}).items():
            if axis == "kick_style" and choice in KICK_STYLE_CHOICES:
                self._kick_style_preference[team_name] = choice
            elif choice in TACTIC_CHOICES.get(axis, {}):
                self._tactics_override.setdefault(team_name, {})[axis] = TACTIC_CHOICES[axis][choice]
        self._plans.clear()

    def replace_tactics(self, team_name: str, choices: Dict[str, Optional[str]]) -> None:
        """The same, but what isn't mentioned is left to the team again. "favored_player"
        is a choice as well, the name of one of its players."""
        for chosen in (self._tactics_override, self._kick_style_preference, self._favored_players):
            chosen.pop(team_name, None)
        if choices.get("favored_player"):
            self._favored_players[team_name] = choices["favored_player"]
        self.update_tactics(team_name, choices)

    def _kick_style_boost(self, team: Team, style: str) -> float:
        """How many times as often as usual a side tries this kick."""
        liked = self._kick_style_preference.get(team.name)
        if liked is None:
            return 1.0
        return KICK_STYLE_BOOST if style == liked else OTHER_KICKS

    def _strengths_of(self, team: Team) -> Dict[str, float]:
        """Of the players on the field. Worked out once for every drive."""
        if team.name not in self._plans:
            self._plans[team.name] = strengths(self._active[team.name].values())
        return self._plans[team.name]

    def _plan(self, team: Team, axis: str) -> float:
        chosen = self._tactics_override.get(team.name, {}).get(axis)
        return natural_plan(axis, self._strengths_of(team)) if chosen is None else chosen

    def _kick_tendency(self, team: Team) -> float:
        """Above 0 a side kicks for ground, below 0 it keeps the ball in hand."""
        return self._plan(team, "kick_tendency")

    def _defensive_style(self, team: Team) -> float:
        """Above 0 a blitz: the line rushes up and leaves no time, but space
        behind it. Below 0 a drift: it waits and moves across with the ball."""
        return self._plan(team, "defensive_style")

    def _attack_shape_tendency(self, team: Team) -> float:
        """Above 0 a side goes through its forwards, below 0 out to its backs."""
        return self._plan(team, "attack_shape")

    def _plans_pay(self, attacking: Team, defending: Team) -> float:
        """What the plans of both sides are worth to the attack, in points of
        ability."""
        own, theirs = self._strengths_of(attacking), self._strengths_of(defending)
        return (
            plan_pays("attack_shape", self._attack_shape_tendency(attacking), own, theirs)
            + plan_pays("kick_tendency", self._kick_tendency(attacking), own, theirs)
            - plan_pays("defensive_style", self._defensive_style(defending), theirs, own)
            + favourite_pays(self._active[attacking.name].values(), self._favored_players.get(attacking.name))
        )

    def _score_pressure(self, team: Team) -> float:
        """-1 to 1, in the second half only: above 0 a side is behind and has
        to take risks, below 0 it has a lead to protect."""
        if self._minute < 40:
            return 0.0
        urgency = self._clamp((self._minute - 40) / 40, 0.3, 1.0)
        return self._clamp(-self._current_score_diff_for(team) / A_LOT, -1.0, 1.0) * urgency

    def _careful_start(self) -> float:
        """The part of the usual risks that both sides take at this minute."""
        since = self._minute if self._minute < 40 else self._minute - 40
        return CAREFUL + (1 - CAREFUL) * min(1.0, since / CAREFUL_MINUTES)
