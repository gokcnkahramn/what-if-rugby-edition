"""How likely each way to score is in a phase of the Old Engine."""

from __future__ import annotations

from typing import Dict, List, NamedTuple, Optional, Tuple

from ...models.player import Player
from ...models.position import Position
from ...models.team import Team
from ..rules.zones import Side

# A try by the whole team in one phase: between equal sides, and what being
# better adds (`Drive.edge`).
TRY_EDGE_BASE, TRY_EDGE_COEFFICIENT = 0.20, 0.10
TRY_EDGE_MIN, TRY_EDGE_MAX = 0.02, 0.45
# At first the defence is still in order: by phase, 1 from the third.
PHASE_TRY_RAMP: Dict[int, float] = {1: 0.3, 2: 0.7}
# By where the ball is, seen from the attack.
ZONE_TRY_MULTIPLIER = {"attacking_tryline": 1.15, "attacking_22": 1.0, "midfield": 0.4, "own_22": 0.08, "own_tryline": 0.03}
CLOSE_TO_THE_LINE = ("attacking_tryline", "attacking_22")

# A line that rushes up has nobody behind it once it is beaten: so much more
# often it is a try.
BEATEN_BLITZ = 0.2

# How much of what is possible one player makes of it alone. The rest of the
# tries are the work of the team.
INDIVIDUAL_BREAKS = 0.35


class Break(NamedTuple):
    """A try that is mostly one player's work, or that of a kicker and a chaser."""
    chance: float
    told_as: str  # a kind of `phrases.py`
    scorer: Player
    kicker: Optional[Player] = None


class Chances:
    """Part of `MatchEngine`: the chances of a try."""

    def _try_chance(self, defending: Team, edge: float, phase: int, zone: str) -> float:
        chance = self._clamp(TRY_EDGE_BASE + edge * TRY_EDGE_COEFFICIENT, TRY_EDGE_MIN, TRY_EDGE_MAX)
        chance *= PHASE_TRY_RAMP.get(phase, 1.0) * ZONE_TRY_MULTIPLIER[zone]
        chance *= 1.0 + max(0.0, self._defensive_style(defending)) * BEATEN_BLITZ
        return self._clamp(chance - 0.02, 0.005, 0.45) if self.weather == "wet" else chance

    def _individual_breaks(self, attacking: Team, defending: Team, zone: str) -> List[Break]:
        """What the half-backs and wings on the field can do by themselves
        here. They decide it by their own abilities, not by the team's."""
        style = self._defensive_style(defending)
        drift, blitz = max(0.0, -style), max(0.0, style)
        # A drift defence is there to stop this. But the ball can go over it.
        by_hand = 1.0 - drift * 0.5
        over_the_drift = by_hand * (1.0 + drift * 0.6)
        nine, ten = (self._player_at(attacking, p) for p in (Position.SCRUM_HALF, Position.FLY_HALF))
        near, far = self._wings(attacking)
        breaks = []
        if zone in CLOSE_TO_THE_LINE and nine:
            skill = self._skill(nine, "pace", "game_intelligence")
            breaks.append(Break(self._clamp((skill - 60) / 400, 0.0, 0.05) * by_hand, "try_snipe", nine))
        if zone in CLOSE_TO_THE_LINE and near:
            skill = self._skill(near, "footwork", "pace")
            breaks.append(Break(self._clamp((skill - 60) / 350, 0.0, 0.05) * by_hand, "try_wing", near))
        if zone in CLOSE_TO_THE_LINE and ten and far:
            skill = (self._skill(ten, "kicking_game", "game_intelligence") + self._skill(far, "aerial", "pace")) / 2
            chance = self._clamp((skill - 62) / 320, 0.0, 0.045) * over_the_drift
            breaks.append(Break(chance * self._kick_style_boost(attacking, "cross_field"), "try_cross_field", far, ten))
        if zone == "attacking_tryline" and nine and near:
            skill = (self._skill(nine, "kicking_game", "game_intelligence") + self._skill(near, "pace", "footwork")) / 2
            chance = self._clamp((skill - 62) / 340, 0.0, 0.04)
            breaks.append(Break(chance * self._kick_style_boost(attacking, "grubber"), "try_grubber", near, nine))
        # Behind a line that rushes up there is room, unless it stands on its own line.
        if zone in ("attacking_22", "midfield") and blitz > 0.15 and ten and near:
            skill = (self._skill(ten, "kicking_game", "game_intelligence") + self._skill(near, "pace", "footwork")) / 2
            chance = self._clamp((skill - 64) / 360, 0.0, 0.035) * (1.0 + blitz * 0.6)
            breaks.append(Break(chance * self._kick_style_boost(attacking, "chip"), "try_chip", near, ten))
        brilliance = self._room_for_brilliance(attacking)
        return [b._replace(chance=b.chance * brilliance) for b in breaks]

    def _room_for_brilliance(self, team: Team) -> float:
        """More of it with a plan that goes through the backs and when points
        are needed, less in the cagey first minutes of a half."""
        return (
            INDIVIDUAL_BREAKS
            * (1.0 + max(0.0, -self._attack_shape_tendency(team)) * 0.4)
            * (1.0 + self._score_pressure(team) * 0.3)
            * self._careful_start()
        )

    def _player_at(self, team: Team, position: Position) -> Optional[Player]:
        slot = self._active[team.name].get(position)
        return slot.player if slot else None

    def _wings(self, team: Team) -> Tuple[Optional[Player], Optional[Player]]:
        """The wing on the ball's side of the pitch and the other one."""
        wings = [self._player_at(team, p) for p in (Position.LEFT_WING, Position.RIGHT_WING)]
        if self._side is Side.MIDDLE:
            return None, None
        return tuple(wings if self._side is Side.LEFT else reversed(wings))

    def _skill(self, player: Player, *abilities: str) -> float:
        """The average of two abilities, on the day (`_player_skill`)."""
        return self._player_skill(player, *(getattr(player.attributes, name) for name in abilities))
