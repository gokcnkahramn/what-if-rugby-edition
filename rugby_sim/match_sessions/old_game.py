"""A match on the Old Engine as somebody sees it who watches it.

The engine plays a few minutes at once. They are shown line by line, each with the
line-ups, ratings and statistics as they were when it was written, and with the
quiet minutes in between.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import replace
from typing import Deque, Dict, List, NamedTuple, Optional, Sequence, Tuple

from ..engine.commentary import CommentaryEvent
from ..engine.match_engine import MatchEngine
from ..engine.moments import moment_of
from ..engine.results import MatchResult, TeamMatchStats
from ..engine.rules.replacements import PlannedChange
from ..models.player import Player
from ..models.position import Position
from .before import Setup
from .game import Game, Penalty
from .sheet import SIDES, Listed, Sheet

# How long somebody looks at a line, and at a minute without one. The rest of the
# match flies by if he only wants to see its moments.
MOMENT_S, LINE_S, QUIET_MINUTE_S = 3.5, 1.7, 0.5
FLIES_BY_S = 0.06

_WHERE = {"own_tryline": "On your own line", "own_22": "In your own 22", "midfield": "In midfield",
          "attacking_22": "In their 22", "attacking_tryline": "On their line"}


class Shown(NamedTuple):
    minute: int
    lines: int  # how much of the commentary has been told
    sheets: Dict[str, Sheet]
    stats: Dict[str, TeamMatchStats]


class Asked(NamedTuple):
    """A change the manager wants, for as long as the commentary hasn't come to it."""

    line: int
    side: str
    position: Position
    comes: "Player | Position"  # somebody from the bench, or the one to change places with


class OldGame(Game):
    knows_weather = True

    def __init__(self, setup: Setup):
        self._setup = setup
        self._engine = engine = MatchEngine(
            setup.home, setup.away, seed=setup.seed, weather=setup.weather, initial_condition=setup.initial_condition,
            home_advantage_for=setup.home_advantage_for, decide_winner=setup.decide_winner,
            decision_teams=[setup.team(side).name for side in setup.managed_sides], mood=setup.mood,
        )
        for side in SIDES:
            engine.replace_tactics(setup.team(side).name, setup.tactics[side])
        engine.start()
        for side in SIDES:
            self.set_plan(side, setup.plans[side])
        engine.on_line = self._is_written
        self._shown = self._now(0)
        self._coming: Deque[Shown] = deque()  # played, but not shown yet
        self._asked: List[Asked] = []

    def _is_written(self, line: CommentaryEvent) -> None:
        self._coming.append(self._now(line.minute))

    def _now(self, minute: int) -> Shown:
        return Shown(minute, len(self._engine.result.events), {side: self._sheet_now(side) for side in SIDES},
                     {side: self._stats_now(side) for side in SIDES})

    # -- the match goes on -------------------------------------------------------------

    def _step(self) -> None:
        self.show_more(False)

    def _standing(self) -> tuple:
        return self.minute, self.score, len(self._engine.result.events)

    def show_more(self, moments_only: bool) -> float:
        self.steps += 1
        if not self._coming:
            self._play_a_drive()
        coming, last = self._coming[0], self._shown
        if coming.minute > last.minute + 1:
            self._shown = last._replace(minute=last.minute + 1)
        else:
            self._shown = self._coming.popleft()
            self._shown = self._shown._replace(minute=max(coming.minute, last.minute))
        if self._shown.lines > last.lines and moment_of(self._last_line.kind):
            return MOMENT_S
        if moments_only:
            return FLIES_BY_S
        return LINE_S if self._shown.lines > last.lines else QUIET_MINUTE_S

    def _play_a_drive(self) -> None:
        engine = self._engine
        engine.advance_to(engine.minute + 1)
        self._complete()

    def _complete(self) -> None:
        """The last line gets everything that followed from it."""
        engine = self._engine
        if engine.is_finished():
            engine.finish()
        now = self._now(engine.minute)
        if self._coming:
            self._coming[-1] = now._replace(minute=self._coming[-1].minute)
        if not self._coming or self._coming[-1].minute < now.minute:
            self._coming.append(now)

    def rush(self) -> None:
        if not self._coming:
            self._play_a_drive()
        self._show_all()

    def _show_all(self) -> None:
        self._shown = self._coming.pop()
        self._coming.clear()

    # -- what the manager does ------------------------------------------------------------

    def substitute(self, side: str, position: Position, player: Player) -> bool:
        return self._change(side, position, player)

    def swap(self, side: str, one: Position, other: Position) -> bool:
        return self._change(side, one, other)

    def _change(self, side: str, position: Position, comes: "Player | Position") -> bool:
        """The engine is always at a stoppage. If there is something left to show before
        that, the change waits for it."""
        engine, team, sheet = self._engine, self._setup.team(side), self.sheet(side)
        playing = engine.active_lineup(team)
        for place in (position, comes) if isinstance(comes, Position) else (position,):
            if engine.is_off_field(team, place) or playing[place].player is not sheet.at(place).player:
                return False
        waits = bool(self._coming)
        change = engine.swap_positions if isinstance(comes, Position) else engine.apply_substitution
        if not change(team, position, comes):
            return False
        if waits:
            self._asked.append(Asked(len(engine.result.events), side, position, comes))
        else:
            self._show_all()
        return True

    def set_tactics(self, side: str, choices: dict) -> None:
        self._engine.replace_tactics(self._setup.team(side).name, choices)

    def set_plan(self, side: str, changes: List[PlannedChange]) -> None:
        self._engine.plan_changes(self._setup.team(side), changes)

    def decide_penalty(self, choice: str) -> None:
        self._engine.resolve_pending_decision(choice)
        self._complete()

    def leave_to_the_assistant(self) -> None:
        self._engine.assistant_in_charge = True
        if self._engine.pending_penalty:
            self.decide_penalty("auto")

    # -- what can be seen ---------------------------------------------------------------------

    @property
    def told(self) -> Sequence[CommentaryEvent]:
        return self._engine.result.events[:self._shown.lines]

    @property
    def _last_line(self) -> CommentaryEvent:
        return self._engine.result.events[self._shown.lines - 1]

    @property
    def minute(self) -> int:
        return self._shown.minute

    @property
    def clock_seconds(self) -> float:
        return self._shown.minute * 60.0

    @property
    def score(self) -> Tuple[int, int]:
        return (self._last_line.score_home, self._last_line.score_away) if self._shown.lines else (0, 0)

    @property
    def finished(self) -> bool:
        return self._engine.is_finished() and not self._coming

    @property
    def pending_penalty(self) -> Optional[Penalty]:
        waiting = self._engine.pending_penalty
        if waiting is None or self._coming:
            return None
        return Penalty(self._setup.side_of(waiting["team"]), waiting["can_go_for_posts"], _WHERE[waiting["zone"]])

    @property
    def shootout_winner(self) -> Optional[str]:
        winner = self._engine.result.shootout_winner
        return self._setup.side_of(winner) if winner and self.finished else None

    def sheet(self, side: str) -> Sheet:
        sheet = self._shown.sheets[side]
        self._asked = [asked for asked in self._asked if asked.line > self._shown.lines]
        for asked in self._asked:
            if asked.side == side:
                change = sheet.with_swap if isinstance(asked.comes, Position) else sheet.with_change
                sheet = change(asked.position, asked.comes)
        return sheet

    def _sheet_now(self, side: str) -> Sheet:
        engine, team = self._engine, self._setup.team(side)
        lineup = [self._listed(slot.player, side, position) for position, slot in engine.active_lineup(team).items()]
        return Sheet(lineup, [self._listed(player, side) for player in engine.bench_for(team)], engine.subs_used(team))

    def _listed(self, player: Player, side: str, position: Optional[Position] = None) -> Listed:
        engine, team = self._engine, self._setup.team(side)
        listed = Listed(player, position, engine.condition_for(player), engine.form_level_for(player),
                        engine.momentum_level_for(player, team))
        if position is None:
            return listed
        listed = listed._replace(rating=engine.match_rating_for(team, player))
        back_at = engine.back_at(team, position)
        if back_at is None:
            return listed
        card = next((card["card_type"] for card in reversed(engine.result.card_details)
                     if card["player"] == player.name and card["team"] == team.name), None)
        back_in = None if back_at == math.inf else max(1, back_at - engine.minute)
        return listed._replace(off=True, card=card, back_in=back_in)

    def _stats_now(self, side: str) -> TeamMatchStats:
        team = self._setup.team(side)
        return replace(self._engine.result.stats[team.name], territory_pct=self._engine.territory_pct(team))

    def stats(self) -> Dict[str, TeamMatchStats]:
        return self._shown.stats

    def picture(self) -> None:
        """Only the part of the pitch is known, and that is in the commentary."""
        return None

    def result(self) -> MatchResult:
        return self._engine.finish()
