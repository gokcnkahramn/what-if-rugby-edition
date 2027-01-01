"""One possession of the Old Engine that can decide something, from how it
starts to how it ends."""

from __future__ import annotations

from dataclasses import dataclass

from ...models.position import Position
from ...models.team import Team
from .chances import CLOSE_TO_THE_LINE

# If nothing has happened after so many phases, the defence has held.
MAX_PHASES_PER_DRIVE = 6

# How much the better team is better: a difference of one point between attack
# and defence counts as this many. Measured with `scripts/realism.py`
# ("points of margin per rating point").
STRENGTH_COUNTS = 5.0
# Own rucks lost between equal teams, before the jackals' own abilities.
RUCK_LOST = 0.02


@dataclass
class Drive:
    """What stays the same all through a possession. The chances are per phase."""
    attacking: Team
    defending: Team
    edge: float  # about -1 to 1: how far the attack is better than the defence
    handling: float  # rating of the attack
    penalty_by_defence: float
    penalty_by_attack: float
    ruck_lost: float
    fetcher: float  # the openside flanker's own steal, on top


class Drives:
    """Part of `MatchEngine`: plays one possession phase by phase."""

    def _resolve_drive(self, attacking: Team, defending: Team) -> str:
        """Returns how it ended."""
        self.result.stats[attacking.name].possessions += 1
        if self.rng.random() < self._card_chance(defending):
            self._issue_card(defending)
            self._kick_to_touch(attacking)
            return "card"

        origin, self._next_origin = self._drive_origin(), None
        if origin != "open":
            resolve = self._resolve_scrum if origin == "scrum" else self._resolve_lineout
            outcome = resolve(attacking, defending)
            if outcome != "continue":
                return outcome
        return self._play_phases(self._set_out(attacking, defending))

    def _set_out(self, attacking: Team, defending: Team) -> Drive:
        with_ball, without = self._active_card_penalty(attacking), self._active_card_penalty(defending)
        attack = self._team_sub_rating(attacking, "attack") * with_ball + self._home_advantage(attacking)
        tackling = self._team_sub_rating(defending, "tackling") * without + self._home_advantage(defending)
        handling = self._team_sub_rating(attacking, "handling") * with_ball
        jackals = self._team_sub_rating(defending, "tackle_technique") * without
        discipline = [self._team_sub_rating(attacking, "discipline") * with_ball,
                      self._team_sub_rating(defending, "discipline") * without]

        ruck_lost = self._clamp(RUCK_LOST + (jackals - handling) / 100 * 0.08, 0.005, 0.18)
        blitz = max(0.0, self._defensive_style(defending))
        return Drive(
            attacking, defending,
            edge=(attack - tackling + self._plans_pay(attacking, defending)) / 100 * STRENGTH_COUNTS
            + self._team_legacy_edge(attacking) - self._team_legacy_edge(defending),
            handling=handling,
            penalty_by_attack=self._clamp(0.045 + (70 - discipline[0]) / 100 * 0.055, 0.012, 0.16),
            penalty_by_defence=self._clamp(0.08 + (70 - discipline[1]) / 100 * 0.065, 0.02, 0.22),
            ruck_lost=self._clamp(ruck_lost + blitz * 0.03, 0.01, 0.20),
            fetcher=self._fetcher_chance(defending),
        )

    def _fetcher_chance(self, defending: Team) -> float:
        """An openside flanker who is good at it wins balls of his own."""
        flanker = self._player_at(defending, Position.OPENSIDE_FLANKER)
        if flanker is None:
            return 0.0
        return self._clamp((self._skill(flanker, "tackle_technique", "game_intelligence") - 60) / 300, 0.0, 0.04)

    def _card_chance(self, defending: Team) -> float:
        """Once in a possession. A line that rushes up mistimes more tackles."""
        discipline = self._team_sub_rating(defending, "discipline") * self._active_card_penalty(defending)
        blitz = max(0.0, self._defensive_style(defending))
        return 0.045 * self._clamp(1.4 - discipline / 70, 0.3, 2.0) * (1 + blitz * 0.3)

    def _play_phases(self, drive: Drive) -> str:
        """Phase after phase until something ends it."""
        self._build_up(drive.attacking, drive.defending)
        outcome, got_close = "continue", False
        for number in range(1, MAX_PHASES_PER_DRIVE + 1):
            outcome = self._resolve_phase(drive, number)
            got_close = got_close or self._zone_relative_to(drive.attacking) in CLOSE_TO_THE_LINE
            if outcome != "continue":
                break
        else:
            self._tell("held", drive.attacking)
            outcome = "held"
        stats = self.result.stats[drive.attacking.name]
        stats.red_zone_possessions += got_close
        stats.red_zone_tries += got_close and outcome == "try"
        return outcome
