"""Kicks from hand of the Old Engine that give up the ball for ground."""

from __future__ import annotations

from typing import Optional

from ...models.position import Position
from ...models.team import Team

# One step between two zones, in metres: about 100 m of pitch in 4 steps.
KICKING_METRES_PER_ZONE_STEP = 22
# A side in its own 22 mostly kicks its way out: this many times as often as
# it kicks from the middle of the pitch.
EXIT_KICK = 4.0


class TerritorialKicks:
    """Part of `MatchEngine`: box kicks and clearing kicks."""

    def _kick_for_territory(self, attacking: Team, defending: Team, zone_rel: str) -> Optional[str]:
        """"box_kick" or "charge_down" if the half-backs kick instead of
        playing on, else None. The other side has the ball next."""
        slots = [self._active[attacking.name].get(p) for p in (Position.SCRUM_HALF, Position.FLY_HALF)]
        if zone_rel not in ("own_tryline", "own_22", "midfield") or None in slots:
            return None
        half_backs = [slot.player for slot in slots]
        skill = sum(self._form_adjusted(p, p.attributes.kicking_game) for p in half_backs) / 2
        if self.rng.random() >= self._kick_chance(attacking, defending, skill, zone_rel):
            return None

        kicker = max(reversed(half_backs), key=lambda p: p.attributes.kicking_game)
        self._note(attacking, kicker, kicks=1)
        catcher = self._active[defending.name].get(Position.FULLBACK)
        catching = catcher.player.attributes.aerial if catcher else 50.0
        if self.rng.random() < self._clamp((catching - skill) / 400 + 0.03, 0.01, 0.12):
            self._lose_the_ball(attacking, defending)
            self._tell("charge_down", attacking, kicker)
            return "charge_down"
        self._move_ball(attacking)
        stats = self.result.stats[attacking.name]
        stats.kicks_successful += 1
        stats.kicking_metres += KICKING_METRES_PER_ZONE_STEP
        self._tell("territorial_kick", attacking, kicker)
        return "box_kick"

    def _kick_chance(self, attacking: Team, defending: Team, skill: float, zone_rel: str) -> float:
        """More with good kickers, a kicking game plan, a lead to protect or a
        rushing defence that leaves space behind it."""
        chance = self._clamp((skill - 55) / 250, 0.0, 0.30)
        chance *= 1.0 - self._score_pressure(attacking) * 0.35
        chance *= 1.0 + max(0.0, self._defensive_style(defending)) * 0.4
        chance *= 1.0 + max(0.0, self._kick_tendency(attacking)) * 0.5
        if zone_rel != "midfield":
            chance *= EXIT_KICK
        return self._clamp(chance, 0.0, 0.60) * self._kick_style_boost(attacking, "box_kick")
