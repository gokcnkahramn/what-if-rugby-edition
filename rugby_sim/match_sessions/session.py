"""A match that somebody watches and manages, on either engine."""

from __future__ import annotations

import threading
import uuid
from typing import Callable, Dict, List, Optional, Sequence, Tuple, Type

from ..engine.commentary import CommentaryEvent
from ..engine.moments import moment_of
from ..engine.results import MatchResult
from ..engine.rules.match_day import MATCH_MINUTES, MAX_SUBSTITUTIONS
from ..engine.rules.replacements import PlannedChange, usual_changes
from ..engine.rules.tactics import KICK_STYLE_CHOICES, PENALTY_CHOICES, TACTIC_CHOICES
from ..models.player import Player
from ..models.position import Position
from .before import BeforeKickOff, Setup
from .clock import Clock
from .game import Game, Penalty
from .old_game import OldGame
from .record import Decision, decision
from .sheet import Listed, Sheet
from .spatial_game import SpatialGame

GAMES: Dict[str, Type[Game]] = {"old": OldGame, "spatial": SpatialGame}
SPEEDS = (1, 2, 4, 8)
# Everything, or only the moments that count.
VIEWS = ("full", "moments")
# What makes the match stop for whoever manages a side, so that he can react.
STOPS_FOR = ("injury", "red_card")


class Refused(ValueError):
    """That can't be done, and why."""


class MatchSession:
    """Whoever reads or changes it from outside holds `lock`."""

    def __init__(self, engine: str, setup: Setup, match_id: Optional[str] = None):
        self.id = match_id or uuid.uuid4().hex
        self.setup = setup
        self.engine = self._known(engine)
        self.kicked_off = False
        self._game: Game = BeforeKickOff(setup)
        self.paused = False
        self.to_the_end = False
        # Why the match has stopped by itself: {"kind", "side", "player"}.
        self.attention: Optional[dict] = None
        self.speed = 1
        self.view = "full"
        self.lock = threading.RLock()
        self._until_the_next_moment = False
        self._to_be_shown = 0.0  # seconds; below 0 there is still something to look at
        self._clock = Clock(self)
        # All it takes to have the same match again, see `record.py`. `on_save` is called with
        # the match whenever it is worth it.
        self.decisions: List[Decision] = []
        self.begins_again = False
        self.on_save: Callable[[MatchSession], None] = lambda match: None

    # -- the match goes on ---------------------------------------------------------------

    @decision
    def kick_off(self) -> None:
        if not self.kicked_off:
            self._game = GAMES[self.engine](self.setup)
            self.kicked_off = True

    def look(self) -> None:
        """Somebody is watching: the clock goes on, and for a while without him too. Without
        any look the match goes on by `watch_for` alone."""
        if self.kicked_off:
            self._clock.somebody_looks()

    def save(self) -> None:
        with self.lock:
            self.on_save(self)

    def is_done_with(self) -> None:
        """Its game goes on without it, and nobody has to save it any more."""
        with self.lock:
            self.on_save = lambda match: None

    def watch_for(self, seconds: float, most: int = 10**9) -> None:
        """Plays on for so long, as somebody who watches sees it, but no more than `most`
        steps."""
        with self.lock:
            self._to_be_shown += seconds * self.speed
            for _ in range(most):
                if not self._goes_on() or (self._to_be_shown <= 0 and not self.to_the_end):
                    break
                self._goes_a_step_on()
            # What was too much at once, or passed while the match waited, is not made up for.
            self._to_be_shown = min(self._to_be_shown, 0.0)

    def _goes_on(self) -> bool:
        return self.kicked_off and not (self.paused or self.finished or self._game.pending_penalty)

    def _goes_a_step_on(self) -> None:
        if self.to_the_end:
            self._game.rush()
            return
        told = len(self._game.told)
        self._to_be_shown -= self._game.show_more(self.view == "moments" or self._until_the_next_moment)
        for line in self._game.told[told:]:
            self._hears(line)

    def _hears(self, line: CommentaryEvent) -> None:
        moment, side = moment_of(line.kind), self.setup.side_of(line.team)
        if self._until_the_next_moment and moment:
            self.paused, self._until_the_next_moment = True, False
        if (moment in STOPS_FOR and side in self.setup.managed_sides) or (line.kind == "half_time" and self.setup.managed_sides):
            self.attention = {"kind": line.kind if moment == "period" else moment, "side": side, "player": line.player}
            self.paused, self._until_the_next_moment = True, False

    def pause(self) -> None:
        self._still_managed()
        self.paused, self._until_the_next_moment = True, False

    def resume(self) -> None:
        """A penalty that waits for its decision goes on waiting."""
        self.paused, self.attention = False, None

    def go_to_next_moment(self) -> None:
        """Shows only that, and stops after it."""
        self._still_managed()
        self.resume()
        self._until_the_next_moment = True

    @decision
    def simulate_to_the_end(self) -> None:
        """Plays the rest as fast as the computer can. Nobody manages a side any more."""
        if not self.kicked_off:
            self.kick_off()
        self.resume()
        self.to_the_end, self._until_the_next_moment = True, False
        if not self.finished:
            self._game.leave_to_the_assistant()

    def set_speed(self, speed: int) -> None:
        if speed not in SPEEDS:
            raise Refused(f"the speed has to be one of {', '.join(map(str, SPEEDS))}")
        self.speed = speed

    def set_view(self, view: str) -> None:
        if view not in VIEWS:
            raise Refused(f"a match is watched in one of these ways: {', '.join(VIEWS)}")
        self.view = view

    # -- what a manager does --------------------------------------------------------------

    def choose_engine(self, engine: str) -> None:
        if self.kicked_off:
            raise Refused("the match has kicked off, it stays on its engine")
        self.engine = self._known(engine)

    @staticmethod
    def _known(engine: str) -> str:
        if engine not in GAMES:
            raise Refused(f"unknown engine {engine!r}")
        return engine

    @decision
    def substitute(self, side: str, position: Position, player: Player) -> None:
        """Before kick-off the two change places, after it that is one of the
        replacements, and it is made as soon as the ball is dead."""
        self._may_change(side)
        sheet = self.sheet(side)
        off = self._plays(sheet, position)
        if not sheet.can_come_on(player):
            raise Refused(f"{player.name} isn't on the bench")
        if sheet.subs_used >= MAX_SUBSTITUTIONS:
            raise Refused(f"all {MAX_SUBSTITUTIONS} replacements are used")
        if not self._game.substitute(side, position, player):
            raise Refused(f"too late, something has happened to {off.player.name}")
        self._forgets_an_absent_favourite(side)

    @decision
    def call_up(self, side: str, on_the_bench: Player, reserve: Player) -> None:
        """One of the reserves gets the seat of somebody on the bench."""
        game, sheet = self._before_kick_off(), self.sheet(side)
        if not any(listed.player is on_the_bench for listed in sheet.bench):
            raise Refused(f"{on_the_bench.name} isn't on the bench")
        if not any(listed.player is reserve for listed in sheet.reserves):
            raise Refused(f"{reserve.name} isn't one of the reserves")
        game.call_up(side, on_the_bench, reserve)
        self._forgets_an_absent_favourite(side)

    @decision
    def pick(self, side: str) -> None:
        """The assistant names the team."""
        self._before_kick_off().pick(side)
        self._forgets_an_absent_favourite(side)

    def _before_kick_off(self) -> BeforeKickOff:
        if not isinstance(self._game, BeforeKickOff):
            raise Refused("the match has kicked off, the team is named")
        return self._game

    def _forgets_an_absent_favourite(self, side: str) -> None:
        named = [player.name for player in self.setup.team(side).lineup.matchday_squad()]
        if self.tactics[side].get("favored_player") not in named:
            self.tactics[side].pop("favored_player", None)

    @decision
    def swap(self, side: str, one: Position, other: Position) -> None:
        """Two players on the field change places. That costs nothing."""
        self._may_change(side)
        if one is other:
            raise Refused("it takes two different positions")
        sheet = self.sheet(side)
        first = self._plays(sheet, one)
        self._plays(sheet, other)
        if not self._game.swap(side, one, other):
            raise Refused(f"too late, something has happened to {first.player.name}")

    @decision
    def set_tactics(self, side: str, choices: dict) -> None:
        """Replaces all this side has chosen. What isn't named is left to the team."""
        self._may_change(side)
        choices = {axis: choice for axis, choice in choices.items() if choice}
        known = {**TACTIC_CHOICES, "kick_style": KICK_STYLE_CHOICES,
                 "favored_player": [p.name for p in self.setup.team(side).lineup.matchday_squad()]}
        for axis, choice in choices.items():
            if choice not in known.get(axis, ()):
                raise Refused(f"unknown choice {choice!r} for {axis}")
        self.setup.tactics[side] = choices
        self._game.set_tactics(side, choices)

    @decision
    def plan_changes(self, side: str, changes: Optional[Sequence[Tuple[Player, Position, int]]]) -> None:
        """Who comes on, where and in which minute, instead of all that was planned before.
        None: as the assistant would do it."""
        self._may_change(side)
        lineup = self.setup.team(side).lineup
        plan = usual_changes(lineup) if changes is None else [self._planned(lineup.bench, *change) for change in changes]
        if any(len(set(ones)) < len(plan) for ones in ([change.seat for change in plan], [change.position for change in plan])):
            raise Refused("nobody can be planned for two changes")
        self.setup.plans[side] = sorted(plan, key=lambda change: change.minute)
        self._game.set_plan(side, plan)

    @staticmethod
    def _planned(bench: List[Player], player: Player, position: Position, minute: int) -> PlannedChange:
        seat = next((seat for seat, one in enumerate(bench) if one is player), None)
        if seat is None:
            raise Refused(f"{player.name} isn't on the bench")
        if not 0 < minute < MATCH_MINUTES:
            raise Refused("a change has to be planned for a minute of the match")
        return PlannedChange(seat, position, minute)

    @decision
    def decide_penalty(self, choice: str) -> None:
        """`choice`: one of `PENALTY_CHOICES`, or "auto" to leave it to the team."""
        penalty = self.pending_penalty
        if penalty is None:
            raise Refused("no penalty is waiting for a decision")
        if choice not in PENALTY_CHOICES + ("auto",):
            raise Refused(f"unknown choice {choice!r} for a penalty")
        if choice == "posts" and not penalty.can_go_for_posts:
            raise Refused("this penalty is too far out for a kick at the posts")
        self._game.decide_penalty(choice)

    def _still_managed(self) -> None:
        if self.finished or self.to_the_end:
            raise Refused("this match is over, there is nothing left to manage")

    def _may_change(self, side: str) -> None:
        self._still_managed()
        if self.kicked_off and side not in self.setup.managed_sides:
            raise Refused(f"{self.setup.team(side).name} have a manager of their own")

    @staticmethod
    def _plays(sheet: Sheet, position: Position) -> Listed:
        listed = sheet.at(position)
        if listed is None or listed.off:
            raise Refused(f"nobody plays as {position.value.lower()} at the moment")
        if listed.leaving:
            raise Refused(f"{listed.player.name} is going off already")
        return listed

    # -- what can be seen -------------------------------------------------------------------

    @property
    def game(self) -> Game:
        return self._game

    @property
    def weather(self) -> str:
        """What it is played in."""
        return self.setup.weather if GAMES[self.engine].knows_weather else "dry"

    @property
    def finished(self) -> bool:
        return self._game.finished

    @property
    def pending_penalty(self) -> Optional[Penalty]:
        return self._game.pending_penalty

    @property
    def events(self) -> Sequence[CommentaryEvent]:
        return self._game.told

    @property
    def minute(self) -> int:
        return self._game.minute

    @property
    def score(self) -> tuple:
        return self._game.score

    @property
    def tactics(self) -> Dict[str, dict]:
        return self.setup.tactics

    def sheet(self, side: str) -> Sheet:
        return self._game.sheet(side)

    def result(self) -> MatchResult:
        if not self.finished:
            raise Refused("this match isn't over yet")
        return self._game.result()
