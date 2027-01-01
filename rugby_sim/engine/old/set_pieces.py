"""Scrums and lineouts of the Old Engine."""

from __future__ import annotations

import random
from typing import Callable, List, Optional, Tuple

from ...models.player import Player
from ...models.position import Position
from ...models.team import SquadSlot, Team
from ..rules import set_pieces
from ..rules.form import MOMENTUM_RATING_DELTA
from .chances import CLOSE_TO_THE_LINE


# How often an ordinary number 8 or hooker scores straight from a scrum or a
# maul close to the line.
PUSHOVER_TRY, MAUL_TRY = 0.05, 0.14


class SetPieces:
    """Part of `MatchEngine`: who wins a scrum or lineout, and how."""

    def _front_row(self, team: Team) -> List[Player]:
        """The best scrummager first. The hooker counts only without props."""
        props = [self._active[team.name].get(p) for p in (Position.LOOSEHEAD_PROP, Position.TIGHTHEAD_PROP)]
        slots = [slot for slot in props if slot] or [s for s in self._active[team.name].values() if s.position is Position.HOOKER]
        return sorted((slot.player for slot in slots), key=lambda p: -p.attributes.scrummaging)

    def _jumper(self, team: Team) -> Optional[Player]:
        """Who takes a lineout: mostly the best of those who jump."""
        slots = [s for s in self._active[team.name].values() if s.position in set_pieces.JUMPERS]
        if not slots:
            return None
        return self._routine_rng.choices(slots, [s.player.attributes.lineout_jumping ** 4 for s in slots])[0].player

    def _ability_today(self, slot: SquadSlot, value: float) -> float:
        return self._form_adjusted(slot.player, value) * self._stamina_factor(slot.player)

    def _set_piece_strength(self, team: Team, strength: Callable) -> float:
        """`strength` is one of the functions of `rules/set_pieces.py`."""
        pack = self._active[team.name].values()
        momentum = self._team_momentum_level(team) * MOMENTUM_RATING_DELTA
        return (strength(pack, self._ability_today) + momentum) * self._active_card_penalty(team)

    def _contest_scrum(self, attacking: Team, defending: Team, rng: Optional[random.Random]) -> str:
        """One scrum with the attack's put-in, and its statistics. "won",
        "lost", or whose penalty it is: "penalty_won", "penalty_conceded".
        Without `rng` the attack wins it."""
        outcome = "won" if rng is None else set_pieces.scrum_chances(
            self._set_piece_strength(attacking, set_pieces.scrum_strength),
            self._set_piece_strength(defending, set_pieces.scrum_strength),
        ).draw(rng)
        own = self.result.stats[attacking.name]
        own.scrums_contested += 1
        own.scrums_won += outcome in ("won", "penalty_won")
        if outcome == "lost":
            self._lose_the_ball(attacking, defending, won_by=next(iter(self._front_row(defending)), None))
        return outcome

    def _contest_lineout(self, attacking: Team, defending: Team,
                         rng: Optional[random.Random]) -> Tuple[bool, Optional[Player]]:
        """One lineout with the attack's throw, and its statistics. Whether it
        wins its ball, which it always does without `rng`, and who takes it."""
        lost = rng is not None and rng.random() < set_pieces.lineout_lost_chance(
            self._set_piece_strength(attacking, set_pieces.own_throw_strength),
            self._set_piece_strength(defending, set_pieces.jumping_strength),
        )
        own = self.result.stats[attacking.name]
        own.lineouts_contested += 1
        own.lineouts_won += not lost
        jumper = self._jumper(defending if lost else attacking)
        if lost:
            self._lose_the_ball(attacking, defending, won_by=jumper)
        return not lost, jumper

    def _against_the_head(self, attacking: Team, defending: Team) -> str:
        """The commentary's "by X - Y outscrummaged"."""
        winners, losers = self._front_row(defending), self._front_row(attacking)
        return (f" by {winners[0].name}" if winners else "") + (f" - {losers[-1].name} outscrummaged" if losers else "")

    def _resolve_scrum(self, attacking: Team, defending: Team) -> str:
        """A drive that starts with a scrum. "continue" if the attack comes
        away with the ball, as it mostly does; otherwise how the drive ended."""
        outcome = self._contest_scrum(attacking, defending, self.rng)
        if outcome == "penalty_won":
            self._score_penalty_chance(attacking, defending, "scrum")
            return "penalty"
        if outcome == "penalty_conceded":
            self._score_penalty_chance(defending, attacking, "scrum")
            return "penalty"
        if outcome == "lost":
            self._tell("scrum_lost", defending, how=self._against_the_head(attacking, defending))
            self._record_defensive_intervention(defending, self._zone_relative_to(attacking))
            return "turnover"
        return self._close_to_the_line(attacking, Position.NUMBER_8, "try_scrum", PUSHOVER_TRY)

    def _resolve_lineout(self, attacking: Team, defending: Team) -> str:
        """The same for a drive that starts with a lineout."""
        kept, jumper = self._contest_lineout(attacking, defending, self.rng)
        if not kept:
            self._tell("lineout_lost", defending, jumper)
            self._record_defensive_intervention(defending, self._zone_relative_to(attacking))
            return "turnover"
        self._drives_a_maul(attacking)
        return self._close_to_the_line(attacking, Position.HOOKER, "try_maul", MAUL_TRY)

    def _close_to_the_line(self, attacking: Team, position: Position, told_as: str, chance: float) -> str:
        """Straight from a set piece the number 8 may pick up and drive over,
        or the hooker at the back of a maul. "try" or "continue"."""
        forward = self._player_at(attacking, position)
        if forward is None or self._zone_relative_to(attacking) not in CLOSE_TO_THE_LINE:
            return "continue"
        skill = self._skill(forward, "strength", "game_intelligence")
        # A side that goes through its forwards does this more often.
        through_the_pack = 1.0 + max(0.0, self._attack_shape_tendency(attacking)) * 0.5
        if self.rng.random() >= chance * self._clamp(1 + (skill - 60) / 40, 0.3, 2.0) * through_the_pack:
            return "continue"
        self._score_try(attacking, forward, told_as)
        stats = self.result.stats[attacking.name]
        stats.red_zone_possessions += 1
        stats.red_zone_tries += 1
        return "try"
