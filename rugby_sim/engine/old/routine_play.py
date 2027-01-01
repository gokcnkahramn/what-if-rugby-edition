"""The play between two moments that decide something.

The Old Engine decides a match with some 32 possessions (`drives.py`), one
every two and a half minutes. In a real match the ball changes hands about a
hundred times. What lies between is played here: carries and tackles, kicks
back and forth, the odd knock-on, penalty and lost lineout. Who does the work
follows the real share of the positions in it (`rules/workload.py`) and the
players' abilities.

It never changes a result: it has its own dice, and it ends as it began, with
the ball in the same hands at the same place.
"""

from __future__ import annotations

from typing import Any, Optional

from ...models.position import Position
from ...models.team import Team

# How often the ball goes to the other side and comes back, per minute that
# nothing else takes up. A drive takes up one, a scrum before it another.
EXCHANGES_PER_MINUTE = 0.62
# How a possession ends in which nothing much happens (shares).
ENDINGS = {
    "kick_in_play": 0.64, "kick_into_touch": 0.14, "knock_on": 0.06, "loose_ball": 0.02, "penalty": 0.08, "ruck_lost": 0.09,
}
# Carries before it: of a side that means to kick, and of one that keeps going.
# And in a drive, before it gets to the point.
PHASES_BEFORE_A_KICK, PHASES_OTHERWISE, PHASES_OF_A_BUILD_UP = 1.7, 3.7, 1.4
# In how many possessions the defence gives a penalty away.
PENALTY_WON = 0.16
MAULS_PER_LINEOUT = 0.36
KICK_METRES = 30
# How much a plan with or without the ball in hand changes the share of kicks and
# the number of carries, and a wet ball the share of knock-ons.
PLAN_KICKS, PLAN_CARRIES, WET_BALL = 0.6, 0.35, 1.6

# How the other side starts after ...
_THEN = {"kick_in_play": "open", "kick_into_touch": "lineout", "knock_on": "scrum", "loose_ball": "open",
         "penalty": "lineout", "ruck_lost": "open"}

# How often the commentary mentions it.
TOLD = {
    "kick_in_play": 0.06, "kick_into_touch": 0.15, "knock_on": 0.6, "loose_ball": 0.6, "penalty_to_touch": 0.6,
    "jackal": 1.0, "lineout_lost": 0.7, "maul": 0.12, "break": 0.35, "big_tackle": 0.012, "many_phases": 0.5,
}
A_BREAK = 20  # metres
MANY_PHASES = 8


class RoutinePlay:
    """Part of `MatchEngine`: the ball between the decisive moments."""

    def _play_between(self, attacking: Team, defending: Team, origin: str, since: int) -> None:
        """From minute `since` to now. `attacking` has the ball at the start,
        and again at the end, for its drive, which begins from `origin`."""
        free = self._minute - since - (2 if origin == "scrum" else 1)
        exchanges = self._about(EXCHANGES_PER_MINUTE * max(0, free))
        start = origin
        for number in range(exchanges):
            self._routine_minute = since + 1 + number * free // exchanges
            start = self._possession(attacking, defending, start)
            start = self._possession(defending, attacking, start, origin if number == exchanges - 1 else None)

    def _possession(self, side: Team, other: Team, start: str, leads_to: Optional[str] = None) -> str:
        """`side` has the ball from `start` until it is gone. Returns how
        `other` starts, which is `leads_to` if that is given."""
        self.result.stats[side.name].possessions += 1
        lost = self._set_piece_goes_to(side, other, start, contested=leads_to is None)
        while not lost and self._routine_rng.random() < PENALTY_WON:
            self._phases(side, other, PHASES_OTHERWISE)
            self._routine_penalty(other, side, "defence")
            lost = self._set_piece_goes_to(side, other, "lineout", contested=leads_to is None)
        if lost:
            return lost
        ending = self._ending(side, leads_to)
        kicks = ending.startswith("kick")
        phases = self._phases(side, other, PHASES_BEFORE_A_KICK if kicks else PHASES_OTHERWISE, at_least=0 if kicks else 1)
        if phases >= MANY_PHASES:
            self._mention("many_phases", side, phases=phases)
        self._end_possession(side, other, ending)
        return _THEN[ending]

    def _ending(self, side: Team, leads_to: Optional[str]) -> str:
        """One of `ENDINGS`, of those that lead to a certain start if need be."""
        shares = {ending: share for ending, share in ENDINGS.items() if leads_to in (None, _THEN[ending])}
        for ending in shares:
            if ending.startswith("kick"):
                shares[ending] *= 1 + self._kick_tendency(side) * PLAN_KICKS
            elif self.weather == "wet" and ending in ("knock_on", "loose_ball"):
                shares[ending] *= WET_BALL
        return self._routine_rng.choices(list(shares), list(shares.values()))[0]

    # -- one after the other --------------------------------------------------

    def _build_up(self, side: Team, other: Team) -> None:
        """The first carries of a drive."""
        self._routine_minute = self._minute
        self._phases(side, other, PHASES_OF_A_BUILD_UP, at_least=0)

    def _phases(self, side: Team, other: Team, average: float, at_least: int = 1) -> int:
        """Carries, about `average` of them. Returns how many."""
        plan = 1 - self._kick_tendency(side) * PLAN_CARRIES
        count = at_least + self._few_or_many(max(0.5, average * plan - at_least))
        edge = self._upper_hand(side, other)
        for _ in range(count):
            carry = self._carry(side, other, edge)
            if carry.metres >= A_BREAK:
                self._mention("break", side, carry.carrier, carry.missed_by, metres=carry.metres)
            else:
                self._mention("big_tackle", other, carry.tackler, carry.carrier)
        return count

    def _upper_hand(self, side: Team, other: Team) -> float:
        """-1 to 1: how far the attack is better than the defence."""
        gap = self._team_sub_rating(side, "attack") - self._team_sub_rating(other, "tackling")
        return self._clamp(gap / 25, -1.0, 1.0)

    def _set_piece_goes_to(self, side: Team, other: Team, kind: str, contested: bool) -> Optional[str]:
        """A scrum or lineout with the ball of `side`. None if it keeps it,
        else how `other` goes on. "open" is no set piece at all."""
        if kind == "scrum":
            return self._routine_scrum(side, other, contested)
        return self._routine_lineout(side, other, contested) if kind == "lineout" else None

    def _routine_scrum(self, side: Team, other: Team, contested: bool) -> Optional[str]:
        outcome = self._contest_scrum(side, other, self._routine_rng if contested else None)
        if outcome == "penalty_won":
            self._routine_penalty(other, side, "scrum")
            return self._routine_lineout(side, other, contested)
        if outcome == "penalty_conceded":
            self._routine_penalty(side, other, "scrum")
            return "lineout"
        return "open" if outcome == "lost" else None

    def _routine_lineout(self, side: Team, other: Team, contested: bool) -> Optional[str]:
        kept, jumper = self._contest_lineout(side, other, self._routine_rng if contested else None)
        if not kept:
            self._mention("lineout_lost", other, jumper)
            return "open"
        if self._drives_a_maul(side):
            self._mention("maul", side)
        return None

    def _drives_a_maul(self, side: Team) -> bool:
        """After a lineout of its own."""
        maul = self._routine_rng.random() < MAULS_PER_LINEOUT
        self.result.stats[side.name].mauls += maul
        return maul

    # -- how it ends ----------------------------------------------------------

    def _end_possession(self, side: Team, other: Team, ending: str) -> None:
        if ending in ("knock_on", "loose_ball"):
            player = self._worker(side, "knock_ons").player
            self._lose_the_ball(side, other, player)
            self._mention(ending, side, player)
        elif ending == "penalty":
            self._routine_penalty(side, other, "attack")
        elif ending == "ruck_lost":
            winner = self._worker(other, "turnovers_won").player
            self._lose_the_ruck(side, other, self._upper_hand(side, other), winner)
            self._mention("jackal", other, winner)
        else:
            self._routine_kick(side, other, ending)

    def _routine_kick(self, side: Team, other: Team, ending: str) -> None:
        kicker = self._worker(side, "kicks").player
        self._kick_from_hand(side, kicker)
        if ending == "kick_into_touch":
            self._mention(ending, other, opponent=kicker)
            return
        back_three = (Position.FULLBACK, Position.LEFT_WING, Position.RIGHT_WING)
        catchers = [slot.player for position, slot in self._active[other.name].items() if position in back_three]
        if catchers:
            self._mention(ending, side, kicker, self._routine_rng.choice(catchers))

    def _kick_from_hand(self, side: Team, kicker) -> None:
        """A good one finds grass or touch; a poor one goes straight to them."""
        self._note(side, kicker, kicks=1)
        if self._routine_rng.random() < self._clamp(0.45 + kicker.attributes.kicking_game / 200, 0.4, 0.95):
            stats = self.result.stats[side.name]
            stats.kicks_successful += 1
            stats.kicking_metres += round(self._routine_rng.uniform(0.6, 1.4) * KICK_METRES)

    def _routine_penalty(self, against: Team, awarded: Team, committed_in: str) -> None:
        """Too far out for a shot at goal, so it goes to touch."""
        culprit = self._culprit(against, committed_in)
        self._note(against, culprit, penalties_conceded=1)
        kicker = self._worker(awarded, "kicks").player
        self._kick_from_hand(awarded, kicker)
        self._mention("penalty_to_touch", against, culprit, kicker, reason=self._narrator.offence(committed_in))

    # -- telling it -----------------------------------------------------------

    def _mention(self, kind: str, team: Team, player=None, opponent=None, **details: Any) -> None:
        if self._routine_rng.random() < TOLD[kind]:
            self._tell(kind, team, player, opponent, minute=self._routine_minute, **details)
