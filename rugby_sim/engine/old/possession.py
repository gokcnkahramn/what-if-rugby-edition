"""What one possession of the Old Engine leaves for the next: who has the ball,
where, and how play starts again.
"""

from __future__ import annotations

from typing import Optional

from ...models.team import Team
from ..rules.zones import Side, Zone

# When nothing else decides it, how often a drive starts with a set piece.
DRIVE_ORIGIN_SCRUM_PROB = 0.15
DRIVE_ORIGIN_LINEOUT_PROB = 0.40

# After points the side that conceded kicks off, mostly deep. Now and then its
# chasers win the ball back.
RESTART_REGAINED = 0.15

# How a drive ended -> how the defence starts its own.
_BALL_TO_THE_DEFENCE = {
    "turnover": "open", "charge_down": "open",
    "error": "scrum", "loose_ball": "open",  # after a knock-on
    "box_kick": None, "held": None,
}


class Possession:
    """Part of `MatchEngine`: between two drives."""

    def _set_up_possession(self) -> None:
        # How the next drive starts.
        self._next_team: Optional[Team] = None
        self._next_origin: Optional[str] = None
        self._score_at_restart = (0, 0)

    def _give_ball_to(self, team: Team, origin: Optional[str] = None) -> None:
        """`origin` is "scrum", "lineout" or "open"; None leaves it to chance."""
        self._next_team, self._next_origin = team, origin

    def _drive_origin(self) -> str:
        """How the next drive starts. Settled the first time somebody asks."""
        if not self._next_origin:
            roll = self.rng.random()
            if roll < DRIVE_ORIGIN_SCRUM_PROB:
                self._next_origin = "scrum"
            else:
                self._next_origin = "lineout" if roll < DRIVE_ORIGIN_SCRUM_PROB + DRIVE_ORIGIN_LINEOUT_PROB else "open"
        return self._next_origin

    def _kick_off(self) -> None:
        """A new half: from the middle of the pitch."""
        self._zone, self._side = Zone.MIDFIELD, Side.MIDDLE
        self._next_team = self._next_origin = None

    def _after_the_drive(self, defending: Team, outcome: str) -> None:
        if not self._restart_after_points() and outcome in _BALL_TO_THE_DEFENCE:
            self._give_ball_to(defending, _BALL_TO_THE_DEFENCE[outcome])

    def _restart_after_points(self) -> bool:
        """False if nobody has scored since the last time."""
        before, self._score_at_restart = self._score_at_restart, (self.result.score_home, self.result.score_away)
        if before == self._score_at_restart:
            return False
        home_scored = self._score_at_restart[0] > before[0]
        scored, conceded = (self.home, self.away) if home_scored else (self.away, self.home)
        self._side = Side.MIDDLE
        if self.rng.random() < RESTART_REGAINED:
            self._zone = Zone.MIDFIELD
            self._give_ball_to(conceded, "open")
        else:
            self._zone = Zone.HOME_22 if home_scored else Zone.AWAY_22
            self._give_ball_to(scored, "open")
        return True

    def _kick_to_touch(self, team: Team) -> None:
        """From a penalty: ground is won and the throw stays with `team`."""
        self._move_ball(team)
        self._give_ball_to(team, "lineout")
