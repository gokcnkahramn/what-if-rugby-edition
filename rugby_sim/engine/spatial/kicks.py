"""The ball is in the air, and both sides run to where it comes down."""

from __future__ import annotations

from typing import TYPE_CHECKING, List, Optional, Tuple

from ...models.position import FORWARDS, Position
from . import mistakes, scoring, shapes
from .constants import FIELD_X_MAX, FIELD_X_MIN, FIELD_Y_MAX, MIDDLE_Y
from .movement import move_everybody
from .phase import JOG, RUN, SPRINT, Phase, Places
from .pitch import FORWARD, OTHER, Point, ahead, between, distance, gained, in_own_22, own_metres, to_go, x_at
from .player_agent import PlayerAgent
from .steering import nearest

if TYPE_CHECKING:
    from .simulation import SpatialSimulation

LOOKS_EVERY_S = 0.3
CATCHES_WITHIN_M = 2.2
# So many of each side go for it. The others follow or get back.
GO_FOR_IT = 3
# The kicking side comes up in a line so far behind the ball. The kicker and the
# half-backs stay further back, for the kick that may come back.
LINE_M, COVER_M = 9.0, 20.0
# Who comes down with it when both sides are there: mostly the one it is kicked
# to, who has waited for it. A point of ability in the air counts so much.
RECEIVER_WINS, AERIAL_COUNTS = 0.68, 0.006
DROPPED, DROPPED_IN_A_CONTEST = 0.035, 0.13
# A ball nobody gets to bounces on.
BOUNCES_M, BOUNCES_S = 5.0, 0.8


_COVER = (Position.SCRUM_HALF, Position.FLY_HALF, Position.FULLBACK)


class KickInFlight(Phase):
    def __init__(self, kicker: PlayerAgent, kind: str, start: Point, landing: Point, hang_s: float, goes_out: bool = False,
                 from_the_ground: bool = False):
        """`goes_out`: it crosses the touchline there. `from_the_ground`: a
        kick-off or a drop-out."""
        self.side = None
        self.kicker, self.by = kicker, kicker.team_side
        self.kind = kind
        self.start, self.landing = start, landing
        self.goes_out = goes_out
        self.from_the_ground = from_the_ground
        self._hang_s = hang_s
        self._since = 0.0
        self._from = start
        self._looks_at = 0.0
        self._bounced = 0

    def begin(self, sim: SpatialSimulation) -> None:
        self._since = sim.state.time
        self._run_there(sim)

    def step(self, sim: SpatialSimulation, dt: float) -> None:
        now = sim.state.time
        part = min(1.0, (now - self._since) / self._hang_s)
        sim.state.ball.flies(self._from, self.landing, part)
        move_everybody(sim.state, dt)
        if part >= 1:
            self._comes_down(sim)
        elif now >= self._looks_at:
            self._run_there(sim)

    def _run_there(self, sim: SpatialSimulation) -> None:
        self._looks_at = sim.state.time + LOOKS_EVERY_S
        for side in (self.by, OTHER[self.by]):
            free = sorted(sim.state.free(side), key=lambda a: distance(a.point, self.landing) / a.speed_ms())
            go = [a for a in free if not self._covers(a)][:GO_FOR_IT]
            for i, agent in enumerate(go):
                agent.go((self.landing[0], self.landing[1] + (0, 1.6, -1.6)[i]), SPRINT)
            for agent in free:
                if agent not in go:
                    self._follows(agent)

    def _covers(self, agent: PlayerAgent) -> bool:
        return agent.team_side == self.by and (agent is self.kicker or agent.position in _COVER)

    def _follows(self, agent: PlayerAgent) -> None:
        """The kicking side comes up in a line, the other gets back behind the
        ball."""
        behind = COVER_M if self._covers(agent) else LINE_M
        x = ahead(self.by, self.landing[0], -behind if agent.team_side == self.by else 4.0)
        if gained(agent.team_side, agent.x, x) > 0 and agent.team_side != self.by:
            agent.go(agent.point, JOG)  # is behind it already
        else:
            agent.go((x, agent.y + (self.landing[1] - agent.y) * 0.2), RUN)

    # -- it comes down -----------------------------------------------------------------

    def _comes_down(self, sim: SpatialSimulation) -> None:
        if self.goes_out:
            self._into_touch(sim)
            return
        if to_go(self.by, self.landing[0]) <= 0:
            self._behind_the_line(sim)
            return
        there = {side: [a for a in sim.state.free(side) if distance(a.point, self.landing) <= CATCHES_WITHIN_M]
                 for side in (self.by, OTHER[self.by])}
        catcher = self._who_catches(sim, there[OTHER[self.by]], there[self.by])
        if catcher is None:
            self._bounces(sim)
            return
        contested = bool(there[self.by] and there[OTHER[self.by]])
        if sim.rng.random() < (DROPPED_IN_A_CONTEST if contested else DROPPED) * mistakes.clumsiness(sim, catcher):
            mistakes.knock_on(sim, catcher, self.landing)
            return
        self._is_told(sim, catcher)
        sim.next.picks_up(catcher)

    def _who_catches(self, sim: SpatialSimulation, theirs: List[PlayerAgent], own: List[PlayerAgent]) -> Optional[PlayerAgent]:
        receiver, chaser = nearest(theirs, self.landing), nearest(own, self.landing)
        if receiver is None or chaser is None:
            return receiver or chaser
        better = sim.day.rating(receiver, "aerial") - sim.day.rating(chaser, "aerial")
        return receiver if sim.rng.random() < between(RECEIVER_WINS + better * AERIAL_COUNTS, 0.35, 0.93) else chaser

    def _bounces(self, sim: SpatialSimulation) -> None:
        self._bounced += 1
        forward, rng = FORWARD[self.by], sim.rng
        x = self.landing[0] + forward * rng.uniform(0.2, 1.0) * BOUNCES_M / self._bounced
        y = self.landing[1] + rng.uniform(-1, 1) * BOUNCES_M / 2
        self._from, self.landing = self.landing, (x, between(y, 0, FIELD_Y_MAX))
        self._since, self._hang_s = sim.state.time, BOUNCES_S
        self.goes_out = not 0 < y < FIELD_Y_MAX
        self._run_there(sim)

    def _into_touch(self, sim: SpatialSimulation) -> None:
        """Straight out from outside the own 22: the lineout is where he kicked."""
        other = OTHER[self.by]
        on_the_full = not self._bounced and not in_own_22(self.by, self.start[0]) and sim.rng.random() < 0.06
        mark = (self.start[0] if on_the_full else self.landing[0], self.landing[1])
        self._gains(sim, mark[0])
        sim.story.tell("kick_into_touch", other, None, self.kicker)
        sim.next.lineout(other, mark)

    def _behind_the_line(self, sim: SpatialSimulation) -> None:
        """Who gets there first: a try, or a drop-out for the other side. From its own
        line if it had to make the ball dead, from the 22 if nobody could reach it."""
        other = OTHER[self.by]
        first = min(sim.state.free(self.by) + sim.state.free(other), key=lambda a: distance(a.point, self.landing) / a.speed_ms())
        out = not FIELD_X_MIN < self.landing[0] < FIELD_X_MAX
        if first.team_side == self.by and not out and not self.from_the_ground:
            first.x, first.y = self.landing
            sim.has_the_ball(first)
            scoring.score_try(sim, first, told_as=self.kind, kicker=self.kicker)
        else:
            sim.next.drop_out(other, from_the_22=out or self.from_the_ground)

    def _is_told(self, sim: SpatialSimulation, catcher: PlayerAgent) -> None:
        self._gains(sim, self.landing[0])
        if self.from_the_ground:
            return
        if catcher.team_side == self.by:
            sim.story.tell("kick_regained", self.by, catcher, self.kicker)
        elif own_metres(self.by, self.landing[0]) > 78:
            sim.story.tell("territorial_kick", self.by, self.kicker)
        else:
            sim.story.tell("kick_in_play", self.by, self.kicker, catcher)

    def _gains(self, sim: SpatialSimulation, x: float) -> None:
        metres = round(gained(self.by, self.start[0], x))
        if not self.from_the_ground and metres > 0:
            sim.box.note_side(self.by, kicks_successful=1, kicking_metres=metres)


class RestartKick(Phase):
    """A kick-off or a drop-out, after everybody has got into place."""

    def __init__(self, side: str, from_metres: float, lengths: Tuple[float, float], hang_s: float):
        """`from_metres`: how far from the own line it is taken. `lengths`: the
        shortest and the longest it can be."""
        self.side = None
        self.by = side
        self.start = self.mark = x_at(side, from_metres), MIDDLE_Y
        self._lengths, self._hang_s = lengths, hang_s

    def places(self, sim: SpatialSimulation) -> Places:
        own, other = sim.state.playing(self.by), sim.state.playing(OTHER[self.by])
        return {**shapes.chases_a_kick(self.by, self.start, self._kicker(sim), own),
                **shapes.waits_for_a_kick(OTHER[self.by], self.start, other)}

    def _kicker(self, sim: SpatialSimulation) -> PlayerAgent:
        """Whoever kicks best from hand, of those behind the forwards."""
        own = sim.state.playing(self.by)
        backs = [a for a in own if a.position not in FORWARDS] or own
        return max(backs, key=lambda a: a.player.attributes.kicking_game)

    def begin(self, sim: SpatialSimulation) -> None:
        rng = sim.rng
        x = ahead(self.by, self.start[0], rng.uniform(*self._lengths))
        y = rng.uniform(11, 23)
        sim.next.kick(self._kicker(sim), "restart", self.start, (x, y if rng.random() < 0.5 else FIELD_Y_MAX - y), self._hang_s,
                      from_the_ground=True)
