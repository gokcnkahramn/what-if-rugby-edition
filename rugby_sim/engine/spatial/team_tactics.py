"""How the two sides of a Spatial Engine match want to play, and what that is
worth. The choices and their worth are the ones of the Old Engine
(`rules/tactics.py`, `rules/matchups.py`); what they do on the field is up to
`attack.py`, `defence.py` and `kicking.py`.
"""

from __future__ import annotations

from typing import Dict, Optional

from ..rules.matchups import favourite_pays, natural_plan, plan_pays, strengths
from ..rules.tactics import FAVORED_PLAYER_BOOST, KICK_STYLE_BOOST, KICK_STYLE_CHOICES, OTHER_KICKS, TACTIC_CHOICES
from .match_state import SpatialMatchState
from .pitch import OTHER, SIDES
from .player_agent import PlayerAgent


class TeamPlan:
    """One side's tactics as numbers from -1 to 1."""

    def __init__(self, choices: Optional[Dict[str, Optional[str]]] = None):
        """`choices`: axis of `TACTIC_CHOICES` -> choice, "kick_style" and
        "favored_player" (a name). What is missing follows from the players."""
        choices = choices or {}
        self._chosen = {axis: values[choices[axis]] for axis, values in TACTIC_CHOICES.items() if choices.get(axis) in values}
        self.kick_style = choices.get("kick_style") if choices.get("kick_style") in KICK_STYLE_CHOICES else None
        self.favourite: Optional[str] = choices.get("favored_player") or None
        # Above 0: through the forwards; a line that rushes up; kicks for ground.
        self.attack_shape = self.defensive_style = self.kick_tendency = 0.0

    def suits(self, own: Dict[str, float]) -> None:
        """Works the three out for players with these `strengths`."""
        for axis in TACTIC_CHOICES:
            setattr(self, axis, self._chosen[axis] if axis in self._chosen else natural_plan(axis, own))

    def likes_kick(self, kind: str) -> float:
        """How many times as often as usual this attacking kick is tried."""
        if self.kick_style is None:
            return 1.0
        return KICK_STYLE_BOOST if kind == self.kick_style else OTHER_KICKS

    def looks_for(self, agent: PlayerAgent) -> float:
        """The same for giving the ball to a player."""
        return FAVORED_PLAYER_BOOST if agent.player.name == self.favourite else 1.0


class Plans:
    """Both sides' plans, and what they are worth against each other."""

    def __init__(self, choices: Dict[str, Optional[dict]]):
        self._of = {side: TeamPlan(choices.get(side)) for side in SIDES}
        self._pay = dict.fromkeys(SIDES, 0.0)

    def __getitem__(self, side: str) -> TeamPlan:
        return self._of[side]

    def change(self, side: str, choices: Optional[dict]) -> None:
        """Replaces everything this side had chosen."""
        self._of[side] = TeamPlan(choices)

    def work_out(self, state: SpatialMatchState) -> None:
        """After every change of tactics or players."""
        slots = {side: [a.slot for a in state.playing(side)] for side in SIDES}
        has = {side: strengths(slots[side]) for side in SIDES}
        for side, plan in self._of.items():
            plan.suits(has[side])
        for side, plan in self._of.items():
            own, theirs = has[side], has[OTHER[side]]
            self._pay[side] = (
                plan_pays("attack_shape", plan.attack_shape, own, theirs)
                + plan_pays("kick_tendency", plan.kick_tendency, own, theirs)
                - plan_pays("defensive_style", self._of[OTHER[side]].defensive_style, theirs, own)
                + favourite_pays(slots[side], plan.favourite)
            )

    def pay(self, attacking: str) -> float:
        """What both plans together are worth to a side when it has the ball, in
        points of ability."""
        return self._pay[attacking]
