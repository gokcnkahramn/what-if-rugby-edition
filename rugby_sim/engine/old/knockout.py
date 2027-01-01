"""When a match of the Old Engine ends: after 80 minutes, or for a knockout match
that is still level after extra time, sudden death or a kicking competition.
"""

from __future__ import annotations

from typing import Dict, Optional

from ...models.player import Player
from ...models.team import Team
from ..phrases import ANNOUNCEMENTS
from ..rules.goal_kicks import pick_kicker
from ..rules.knockout import EXTRA_TIME_MINUTES, SUDDEN_DEATH_CAP_MINUTES, kicking_competition
from ..rules.match_day import MATCH_MINUTES


HALF_TIME = MATCH_MINUTES // 2


class Knockout:
    """Part of `MatchEngine`: half time, full time and what follows a draw."""

    def _set_up_knockout(self) -> None:
        # "extra_time", "sudden_death" or "shootout_done"; None before that.
        self._knockout_stage: Optional[str] = None
        self._half_time_announced = False
        self._match_kicker: Dict[str, Player] = {}  # `_best_kicker`

    def is_finished(self) -> bool:
        if not self._started:
            return False
        if self._minute < MATCH_MINUTES:
            return False
        if not self.decide_winner or self.result is None:
            return True
        level = self.result.score_home == self.result.score_away
        if self._knockout_stage in (None, "sudden_death"):
            return not level  # a level match goes on, `_update_knockout_stage`
        return self._knockout_stage == "shootout_done"  # extra time is played to its end

    def _maybe_announce_half_time(self) -> None:
        """After the last drive of the first half. The ball goes back to the
        middle of the pitch; tiredness, cards and momentum stay."""
        if self._half_time_announced or self._minute < HALF_TIME:
            return
        self._half_time_announced = True
        self._kick_off()
        self._announce("half_time")

    def _announce(self, kind: str, team: str = "", **details: str) -> None:
        """A line of commentary for everybody."""
        score = f"{self.result.score_home}-{self.result.score_away}"
        self._add_line(self._event(kind, team, ANNOUNCEMENTS[kind].format(score=score, team=team, **details)))

    def _current_period_cap(self) -> int:
        """The minute at which this half, or period of extra time, ends."""
        if self._knockout_stage == "extra_time":
            return MATCH_MINUTES + EXTRA_TIME_MINUTES
        if self._knockout_stage == "sudden_death":
            return MATCH_MINUTES + EXTRA_TIME_MINUTES + SUDDEN_DEATH_CAP_MINUTES
        return HALF_TIME if self._minute < HALF_TIME else MATCH_MINUTES

    def _update_knockout_stage(self) -> None:
        """After every drive of a match that needs a winner: from full time to
        extra time, to sudden death, to the kicking competition, for as long as
        it is level. `is_finished` says what ends the match in each of them."""
        if not self.decide_winner or self._minute < MATCH_MINUTES:
            return
        level = self.result.score_home == self.result.score_away
        if self._knockout_stage is None:
            if level:
                self._knockout_stage = "extra_time"
                self._kick_off()
                self._announce("extra_time")
        elif self._minute < self._current_period_cap():
            return
        elif self._knockout_stage == "extra_time":
            # None again if extra time found a winner: the match is over.
            self._knockout_stage = "sudden_death" if level else None
            if level:
                self._announce("sudden_death")
        elif self._knockout_stage == "sudden_death" and level:
            self._run_kicking_competition()
            self._knockout_stage = "shootout_done"

    def _best_kicker(self, team: Team) -> Player:
        """Who takes the kicks at goal, the same player for as long as he is on
        the field."""
        on_field = self._active[team.name].values()
        kicker = self._match_kicker.get(team.name)
        if kicker is None or all(slot.player is not kicker for slot in on_field):
            kicker = self._match_kicker[team.name] = pick_kicker(on_field, self.rng)
        return kicker

    def _run_kicking_competition(self) -> None:
        """Decides a match that is still level. The result stays level;
        `shootout_winner` goes through."""
        winner, detail = kicking_competition({team.name: self._best_kicker(team) for team in (self.home, self.away)}, self.rng)
        self.result.shootout_winner, self.result.shootout_detail = winner, detail
        self._announce("kicking_competition", winner, made=f"{detail['home']['made']}-{detail['away']['made']}")
