"""Where on the pitch the Old Engine's match is, and how strongly each side
pushes there.
"""

from __future__ import annotations

from typing import Tuple

from ...models.team import Team
from ..rules.match_day import HOME_ADVANTAGE
from ..rules.zones import SEEN_BY_THE_ATTACK, SIDES, ZONES

# In every phase the ball goes one zone up, one zone back, or stays where it is.
GAINS_GROUND, LOSES_GROUND = 0.35, 0.15
# What a kicking plan adds to the first and what a blitz takes from it.
KICKS_GAIN, BLITZ_STOPS = 0.02, 0.06

# A side that has been winning for years plays more like a unit than its players'
# abilities say. Only where there is a real ranking to go by: `team_legacy_rating`
# comes from `tournament/rankings.py` (unions) or `club_strength.py` (clubs),
# as it stood before the match. In the units of `Drive.edge`.
TEAM_LEGACY_BASELINE = 70.0  # the middle of the ranking
TEAM_LEGACY_SCALE, TEAM_LEGACY_MAX_BONUS = 1 / 40, 0.12
# The same in points of ability.
TEAM_LEGACY_TERRITORY_SCALE = 25.0


class Territory:
    """Part of `MatchEngine`: the place of the ball and what moves it."""

    def _zone_relative_to(self, attacking: Team) -> str:
        """One of `SEEN_BY_THE_ATTACK`."""
        place = ZONES.index(self._zone)
        return SEEN_BY_THE_ATTACK[place if attacking is self.home else -1 - place]

    def _move_ball(self, team: Team, zones: int = 1) -> None:
        """Towards the other side's line, or back if `zones` is below 0."""
        place = ZONES.index(self._zone) + (zones if team is self.home else -zones)
        self._zone = ZONES[self._clamp(place, 0, len(ZONES) - 1)]

    def _advance_zone(self, attacking: Team, defending: Team, edge: float) -> None:
        plans = self._kick_tendency(attacking) * KICKS_GAIN - max(0.0, self._defensive_style(defending)) * BLITZ_STOPS
        forward = self._clamp(GAINS_GROUND + edge * 0.15 + plans, 0.1, 0.65)
        back = self._clamp(LOSES_GROUND - edge * 0.10, 0.05, 0.3)
        roll = self.rng.random()
        if roll < forward:
            self._move_ball(attacking)
        elif roll < forward + back:
            self._move_ball(attacking, -1)

    def _advance_side(self) -> None:
        """Play wanders from one side of the pitch to the other."""
        roll = self.rng.random()
        step = -1 if roll < 0.3 else 1 if roll < 0.6 else 0
        self._side = SIDES[self._clamp(SIDES.index(self._side) + step, 0, len(SIDES) - 1)]

    def _note_territory(self, minutes: int) -> None:
        """Time with the ball in the other side's part of the pitch; in the
        middle it counts half for each."""
        up_the_pitch = min(1.0, max(0.0, (ZONES.index(self._zone) - 1) / 2))
        self._territory_minutes[self.home.name] += minutes * up_the_pitch
        self._territory_minutes[self.away.name] += minutes * (1 - up_the_pitch)

    def territory_pct(self, team: Team) -> float:
        """Of the match so far."""
        total = sum(self._territory_minutes.values())
        return 100 * self._territory_minutes[team.name] / total if total else 50.0

    # -- who has the ball -----------------------------------------------------

    def _pick_attacking_team(self) -> Tuple[Team, Team]:
        """Whoever won the ball or was given it; if that is open, the side
        with the stronger kicking game has it more often."""
        if self._next_team is not None:
            attacking, self._next_team = self._next_team, None
            return attacking, self.away if attacking is self.home else self.home
        home, away = self._territory_pull(self.home), self._territory_pull(self.away)
        home_has_it = home / (home + away) if home + away else 0.5
        if self.weather == "windy":  # anybody's ball
            home_has_it = home_has_it * 0.9 + 0.05
        return (self.home, self.away) if self.rng.random() < home_has_it else (self.away, self.home)

    def _territory_pull(self, team: Team) -> float:
        """How strongly a team wins the ball and the territory, on the day."""
        kicking, catching, hands = (self._team_sub_rating(team, name) for name in ("kicking", "aerial", "handling"))
        pull = kicking * 0.5 + catching * 0.3 + hands * 0.2 + self._home_advantage(team)
        return pull * self._active_card_penalty(team) + self._team_legacy_edge(team) * TEAM_LEGACY_TERRITORY_SCALE

    def _home_advantage(self, team: Team) -> float:
        return HOME_ADVANTAGE if team.name == self.home_advantage_for else 0.0

    def _team_legacy_edge(self, team: Team) -> float:
        rating = (self.team_legacy_rating or {}).get(team.name, TEAM_LEGACY_BASELINE)
        return self._clamp((rating - TEAM_LEGACY_BASELINE) * TEAM_LEGACY_SCALE, -TEAM_LEGACY_MAX_BONUS, TEAM_LEGACY_MAX_BONUS)
