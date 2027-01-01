"""Halves and extra time: when the whistle goes for the last time, and what comes
after it."""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple, Optional, Tuple

from ..phrases import ANNOUNCEMENTS
from ..rules.knockout import EXTRA_TIME_MINUTES, SUDDEN_DEATH_CAP_MINUTES, kicking_competition
from ..rules.match_day import MATCH_MINUTES
from .constants import FIELD_X_MAX, FIELD_Y_MAX
from .phase import Phase, Stoppage
from .pitch import OTHER, SIDES, Point, own_metres

if TYPE_CHECKING:
    from .simulation import SpatialSimulation


class Period(NamedTuple):
    ends_at: int  # minutes on the clock
    title: str  # of the break before it
    announced_as: str = ""  # one of `phrases.ANNOUNCEMENTS`


_FULL_TIME = MATCH_MINUTES
_EXTRA_TIME_OVER = MATCH_MINUTES + EXTRA_TIME_MINUTES
FIRST_HALF = Period(MATCH_MINUTES // 2, "")
SECOND_HALF = Period(_FULL_TIME, "Half-time. The teams change ends", "half_time")
EXTRA_TIME = Period(_FULL_TIME + EXTRA_TIME_MINUTES // 2, "Level after 80 minutes: extra time", "extra_time")
EXTRA_TIME_2 = Period(_EXTRA_TIME_OVER, "Half-time in extra time")
SUDDEN_DEATH = Period(_EXTRA_TIME_OVER + SUDDEN_DEATH_CAP_MINUTES, "Still level: the next score wins", "sudden_death")
_AFTER = {FIRST_HALF: SECOND_HALF, SECOND_HALF: EXTRA_TIME, EXTRA_TIME: EXTRA_TIME_2, EXTRA_TIME_2: SUDDEN_DEATH}
# After these a match is over, unless it needs a winner and has none.
_CAN_BE_THE_LAST = (SECOND_HALF, EXTRA_TIME_2, SUDDEN_DEATH)

# Seconds, for those who watch. The clock stands meanwhile.
BREAK_S = 12
# A side in the other's part of the field plays on at the end of the first half.
KEEPS_PLAYING_FROM_M = 60


class Break(Stoppage):
    """Everybody is at his place for the kick-off when the picture comes back."""

    clock_stands = True

    def __init__(self, period: Period, then: Phase):
        super().__init__(BREAK_S, then, period.title, still_to_play=True)

    def begin(self, sim: SpatialSimulation) -> None:
        sim.personnel.in_the_changing_room()
        super().begin(sim)
        for agent, point in self.then.places(sim).items():
            agent.stands_at(point)


class Periods:
    def __init__(self, sim: SpatialSimulation, decide_winner: bool):
        """`decide_winner`: a match that is level goes on until somebody has won."""
        self._sim = sim
        self._decide_winner = decide_winner
        self._now = FIRST_HALF
        self._kicks_off = sim.rng.choice(SIDES)
        # In every other period the home side plays from right to left.
        self.turned = False
        self.finished = False
        self.half_time_at: Optional[float] = None  # in `SpatialMatchState.time`
        # The winner and `MatchResult.shootout_detail`, if it comes to that.
        self.shootout: Optional[Tuple[str, dict]] = None

    def first_kick(self) -> Phase:
        return self._sim.next.from_halfway(self._kicks_off)

    def shown_at(self, point: Point) -> Point:
        """Where somebody who watches sees that. For the engine the home side attacks to
        the right all match long, on the screen the teams change ends."""
        x, y = point
        if self.turned:
            x, y = FIELD_X_MAX - x, FIELD_Y_MAX - y
        return round(x, 2), round(y, 2)

    @property
    def time_is_up(self) -> bool:
        return self._sim.state.clock_seconds >= self._now.ends_at * 60

    def happy_with_it(self, side: str) -> bool:
        """Would this side kick the ball out now to end the half?"""
        if self._now in _CAN_BE_THE_LAST:
            return self._sim.state.lead(side) > 0
        return own_metres(side, self._sim.state.ball.x) < KEEPS_PLAYING_FROM_M

    def ends_before(self, phase: Phase) -> bool:
        """The whistle goes as soon as the ball is dead after the time is up, but
        not before a penalty or a conversion has been played."""
        if self._now is SUDDEN_DEATH and self._sim.state.lead("home"):
            return True
        return self.time_is_up and phase.ball_is_dead and not phase.still_to_play

    def goes_on_with(self) -> Optional[Phase]:
        """The next period, or None: the match is over."""
        state = self._sim.state
        level = not state.lead("home")
        if self._now in _CAN_BE_THE_LAST and not (level and self._decide_winner):
            self.finished = True
            return None
        if self._now is SUDDEN_DEATH:
            self._to_the_kicking_tee()
            return None
        self._now, before = _AFTER[self._now], self._now
        if self._now.announced_as:
            self._announce(self._now.announced_as)
        self.turned = not self.turned
        self._kicks_off = OTHER[self._kicks_off]
        state.clock_seconds, state.period_ends_at = before.ends_at * 60.0, self._now.ends_at * 60.0
        if self._now is SECOND_HALF:
            self.half_time_at = state.time
        return Break(self._now, self.first_kick())

    def _to_the_kicking_tee(self) -> None:
        """The result stays level, the winner goes through."""
        sim = self._sim
        kickers = {sim.state.name(side): sim.personnel.kicker(side).player for side in SIDES}
        winner, detail = self.shootout = kicking_competition(kickers, sim.rng)
        self._announce("kicking_competition", winner, made=f"{detail['home']['made']}-{detail['away']['made']}")
        self.finished = True

    def _announce(self, kind: str, team: str = "", **details: str) -> None:
        state = self._sim.state
        score = f"{state.score_home}-{state.score_away}"
        self._sim.story.announce(kind, ANNOUNCEMENTS[kind].format(score=score, team=team, **details), team)
