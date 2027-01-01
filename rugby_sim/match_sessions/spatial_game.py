"""A match on the Spatial Engine as somebody sees it who watches it.

Whoever wants to see all of it sees every step at the moment it is played. For the
moments alone the engine plays on until there is one, and then the seconds before it
are shown from the pictures that were taken on the way.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import replace
from typing import Deque, Dict, List, NamedTuple, Optional, Sequence, Tuple

from ..engine.commentary import CommentaryEvent
from ..engine.moments import moment_of
from ..engine.results import MatchResult, TeamMatchStats
from ..engine.rules.replacements import PlannedChange
from ..engine.spatial.constants import SIM_DT
from ..engine.spatial.player_agent import PlayerAgent
from ..engine.spatial.pitch import Point
from ..engine.spatial.result_adapter import spatial_result_to_match_result
from ..engine.spatial.simulation import SpatialSimulation
from ..models.player import Player
from ..models.position import Position
from ..webapp_state import _ID_BY_PLAYER
from .before import Setup
from .game import Game, Penalty
from .sheet import SIDES, Listed, Sheet

# In more than half of the 80 minutes nobody plays. The clock goes this much faster
# then, so a scrum is set in ten seconds and not in a minute.
DEAD_BALL_FASTER = 6
# A moment is shown from so many seconds before it to so many after it.
SECONDS_BEFORE, SECONDS_AFTER = 5.0, 2.0
STEPS_PER_FRAME = 2
# How far the engine plays on before somebody who waits for the next moment sees
# another picture of it, and for how long he sees that.
STEPS_UNSEEN, FLIES_BY_S = 300, 0.06


class Standing(NamedTuple):
    agent: PlayerAgent
    point: Point
    celebrating: bool
    jumping: bool
    changing: bool  # he is about to be replaced, or has just come on


class Frame(NamedTuple):
    second: float  # that was played
    clock_seconds: float
    minute: int
    lines: int  # how much of the commentary has been told
    score: Tuple[int, int]
    possession: Optional[str]
    stoppage: str  # what everybody waits for while the ball is dead
    ball: Point
    players: List[Standing]


class SpatialGame(Game):
    def __init__(self, setup: Setup):
        self._setup = setup
        self._sim = SpatialSimulation(
            setup.home, setup.away, seed=setup.seed, home_tactics=setup.tactics["home"], away_tactics=setup.tactics["away"],
            initial_condition=setup.initial_condition, home_advantage_for=setup.home_advantage_for,
            decide_winner=setup.decide_winner, mood=setup.mood,
        )
        self._sim.manual_penalty_sides = set(setup.managed_sides)
        for side in SIDES:
            self.set_plan(side, setup.plans[side])
        self._sim.step()
        self._last: Deque[Frame] = deque(maxlen=round(SECONDS_BEFORE / (SIM_DT * STEPS_PER_FRAME)))
        self._replay: Deque[Frame] = deque()
        self._seen_until = 0.0  # up to this second everything is shown that belongs to a moment
        self._sheets: Optional[Dict[str, Sheet]] = None  # during a replay: how they were before it

    # -- the match goes on -------------------------------------------------------------

    def show_more(self, moments_only: bool) -> float:
        if self._replay:
            self._replay.popleft()
            if self._replay:
                return SIM_DT * STEPS_PER_FRAME
            self._sheets = None
            if self.pending_penalty or self.finished:
                return 0.0
        if moments_only and self._sim.state.time >= self._seen_until and not self._somebody_celebrates():
            return self._look_for_a_moment()
        takes = SIM_DT / (DEAD_BALL_FASTER if self._sim.phase.ball_is_dead else 1)
        if self._step():
            self._seen_until = self._sim.state.time + SECONDS_AFTER
        return takes

    def _somebody_celebrates(self) -> bool:
        return any(agent.celebrating for agent in self._sim.state.agents)

    def _standing(self) -> tuple:
        state = self._sim.state
        return state.time, state.score_home, state.score_away, len(self._sim.story.events), tuple(state.ball.point)

    def _step(self) -> bool:
        """Was that a moment?"""
        self.steps += 1
        told = len(self._sim.story.events)
        self._sim.step()
        return any(moment_of(line.kind) for line in self._sim.story.events[told:])

    def _look_for_a_moment(self) -> float:
        sim, sheets = self._sim, {side: self._sheet_now(side) for side in SIDES}
        for number in range(STEPS_UNSEEN):
            is_moment = self._step()
            if number % STEPS_PER_FRAME == 0 or is_moment:
                self._last.append(self._frame())
            if is_moment or sim.pending_penalty:
                self._replay, self._last = self._last, deque(maxlen=self._last.maxlen)
                self._sheets, self._seen_until = sheets, sim.state.time + SECONDS_AFTER
                return SIM_DT * STEPS_PER_FRAME
            if sim.finished:
                break
        return FLIES_BY_S

    def rush(self) -> None:
        self._replay.clear()
        self._sheets = None
        for _ in range(STEPS_UNSEEN):
            self._sim.step()

    # -- what the manager does ------------------------------------------------------------

    def substitute(self, side: str, position: Position, player: Player) -> bool:
        return self._sim.personnel.substitute(side, position, player)

    def swap(self, side: str, one: Position, other: Position) -> bool:
        return self._sim.personnel.swap(side, one, other)

    def set_tactics(self, side: str, choices: dict) -> None:
        self._sim.update_tactics(side, choices)

    def set_plan(self, side: str, changes: List[PlannedChange]) -> None:
        self._sim.personnel.plan(side, changes)

    def decide_penalty(self, choice: str) -> None:
        self._sim.resolve_pending_decision(choice)

    def leave_to_the_assistant(self) -> None:
        self._sim.manual_penalty_sides = set()
        self._sim.resolve_pending_decision("auto")

    # -- what can be seen ---------------------------------------------------------------------

    def _frame(self) -> Frame:
        sim, state, seen_at = self._sim, self._sim.state, self._sim.periods.shown_at
        return Frame(
            state.time, state.clock_seconds, state.minute, len(sim.story.events), (state.score_home, state.score_away),
            state.possession, getattr(sim.phase, "title", ""), seen_at(state.ball.point),
            # Somebody in the sin bin has walked out of the picture.
            [Standing(a, seen_at(a.point), a.celebrating, a.jumping, a.substituting or a.new_until > state.time)
             for a in state.agents if a.on_field or a.x >= 0],
        )

    @property
    def _shown(self) -> Frame:
        return self._replay[0] if self._replay else self._frame()

    @property
    def told(self) -> Sequence[CommentaryEvent]:
        events = self._sim.story.events
        return events[:self._replay[0].lines] if self._replay else events

    @property
    def clock_seconds(self) -> float:
        return self._replay[0].clock_seconds if self._replay else self._sim.state.clock_seconds

    @property
    def minute(self) -> int:
        return self._replay[0].minute if self._replay else self._sim.state.minute

    @property
    def score(self) -> Tuple[int, int]:
        return self._replay[0].score if self._replay else (self._sim.state.score_home, self._sim.state.score_away)

    @property
    def finished(self) -> bool:
        return self._sim.finished and not self._replay

    @property
    def pending_penalty(self) -> Optional[Penalty]:
        waiting = self._sim.pending_penalty
        if waiting is None or self._replay:
            return None
        return Penalty(waiting["team"], waiting["can_go_for_posts"], f"{waiting['distance_m']:.0f} m from the posts")

    @property
    def shootout_winner(self) -> Optional[str]:
        shootout = self._sim.periods.shootout
        return self._setup.side_of(shootout[0]) if shootout and self.finished else None

    def sheet(self, side: str) -> Sheet:
        return self._sheets[side] if self._sheets else self._sheet_now(side)

    def _sheet_now(self, side: str) -> Sheet:
        sim = self._sim
        ratings = sim.box.ratings()
        cards = {card["player"]: card["card_type"] for card in sim.state.cards if card["team"] == side}
        lineup = []
        for agent in (a for a in sim.state.agents if a.team_side == side):
            off = not agent.on_field and not agent.substituting
            lineup.append(self._listed(agent.player, side, agent.stamina)._replace(
                position=agent.position, rating=ratings.get((side, agent.player.name)), off=off, leaving=agent.substituting,
                card=cards.get(agent.player.name) if off else None,
                back_in=None if agent.back_at is None else max(1, math.ceil((agent.back_at - sim.state.time) / 60)),
            ))
        bench = [self._listed(player, side, sim.personnel.condition(player)) for player in sim.personnel.bench[side]]
        return Sheet(lineup, bench, sim.personnel.used[side])

    def _listed(self, player: Player, side: str, condition: float) -> Listed:
        day = self._sim.day
        return Listed(player, None, condition, day.form(player), day.shown_momentum(player, side))

    def stats(self) -> Dict[str, TeamMatchStats]:
        box = self._sim.box
        return {side: replace(box.teams[side], territory_pct=box.territory_pct(side)) for side in SIDES}

    def picture(self) -> dict:
        frame = self._shown
        return {
            "second": round(frame.second, 2),
            "possession": frame.possession,
            "stoppage": frame.stoppage,
            "ball": dict(zip("xy", frame.ball)),
            "players": [{
                "id": _ID_BY_PLAYER.get(id(agent.player)), "side": agent.team_side, "position": agent.position.value,
                "x": point[0], "y": point[1], "celebrating": celebrating, "jumping": jumping, "changing": changing,
            } for agent, point, celebrating, jumping, changing in frame.players],
        }

    def result(self) -> MatchResult:
        return spatial_result_to_match_result(self._sim)
