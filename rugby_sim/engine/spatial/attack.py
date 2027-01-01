"""What the side with the ball does with it: which play comes after a ruck, who
passes and who runs, and where everybody else goes meanwhile."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Dict, List, NamedTuple, Optional

from ...models.position import FORWARDS, Position
from ..rules.workload import WORKLOAD
from .constants import FIELD_Y_MAX
from .match_state import SpatialMatchState
from .phase import JOG, RUN, SPRINT
from .pitch import FORWARD, OTHER, Point, ahead, distance, gained, room, to_go
from .player_agent import PlayerAgent
from .steering import nearest

if TYPE_CHECKING:
    from .open_play import OpenPlay
    from .simulation import SpatialSimulation

# How often each play follows: in the middle of the field, and with the line close.
CLOSE_TO_THE_LINE_M = 8
_AFTER_A_RUCK = {"pick_and_go": 0.06, "snipe": 0.04, "forwards": 0.64, "backs": 0.26}
_CLOSE = {"pick_and_go": 0.34, "snipe": 0.07, "forwards": 0.38, "backs": 0.21}
_AFTER_A_SCRUM = {"pick_and_go": 0.10, "snipe": 0.08, "backs": 0.82}
_AFTER_A_LINEOUT = {"forwards": 0.35, "snipe": 0.03, "backs": 0.62}
# What a plan through the forwards or the backs changes about it.
SHAPE_COUNTS = 0.5

# How often somebody passes on, if he can.
_PASSES_ON: Dict[Position, float] = {
    Position.SCRUM_HALF: 0.6, Position.FLY_HALF: 0.78, Position.INSIDE_CENTRE: 0.4, Position.OUTSIDE_CENTRE: 0.32,
    Position.LEFT_WING: 0.3, Position.RIGHT_WING: 0.3, Position.FULLBACK: 0.55,
}
_FORWARD_PASSES_ON = 0.25
# The full-back only joins in now and then, but he is one of the line if the plan is to go
# out to the backs.
_JOINS_IN, _JOINS_THE_BACKS = 0.1, 0.5
# With somebody right in front of him, and once he is through the line.
LAST_MOMENT_PASS, PASS_AFTER_A_BREAK = 0.22, 0.5
PASS_REACH_M = 17.0
# A pass goes backwards by this at least, and by no more than that: least of all
# when nobody was ready for the ball.
BEHIND_M, TOO_FAR_BACK_M, TOO_FAR_BACK_IN_LOOSE_PLAY_M = 0.4, 8.0, 4.0

_ANGLES = tuple((math.cos(math.radians(a)), math.sin(math.radians(a)), abs(a) / 200) for a in (0, 20, -20, 42, -42))
_SEES_M, _GAP_M = 14.0, 4.0
# Nobody runs at a line of defenders as fast as he can. Somebody who means to pass is
# slower, so is somebody who is about to catch one, and the fly-half waits for it.
INTO_CONTACT, BEFORE_A_PASS, ONTO_A_PASS, WAITS_FOR_IT = 0.8, 0.35, 0.55, 0.25


class Play(NamedTuple):
    """What a side means to do with the ball that comes out."""

    name: str  # one of `_AFTER_A_RUCK`, or "kick"
    first: Optional[PlayerAgent]  # who gets the first pass, None if there is none
    kick: Optional[str] = None  # which one (`kicking.KICKS`)


def next_way(state: SpatialMatchState, side: str, y: float, going: int, sim_random: float) -> int:
    """To which side of the pitch the next play goes: on in the same direction as
    long as there is room, mostly."""
    if room(y, going) < 14:
        return -going
    return going if sim_random < 0.8 or room(y, -going) < 25 else -going


def plays_it(playing: List[PlayerAgent], point: Point) -> PlayerAgent:
    """Who gets the ball out of a set piece or a maul: the scrum-half, or without one
    whichever back is closest."""
    half = next((a for a in playing if a.position is Position.SCRUM_HALF), None)
    return half or nearest([a for a in playing if a.position not in FORWARDS] or playing, point)


def choose_play(sim: SpatialSimulation, half: PlayerAgent, going: int, after: str) -> Play:
    """What follows once `half` has the ball. `after`: "ruck", "scrum" or "lineout"."""
    side = half.team_side
    chances = {"scrum": _AFTER_A_SCRUM, "lineout": _AFTER_A_LINEOUT}.get(after, _AFTER_A_RUCK)
    if after == "ruck" and to_go(side, half.x) < CLOSE_TO_THE_LINE_M:
        chances = _CLOSE
    shape = sim.plans[side].attack_shape * SHAPE_COUNTS
    weights = [chance * (1 - shape if name == "backs" else 1 + shape if name != "snipe" else 1) for name, chance in chances.items()]
    name = sim.rng.choices(list(chances), weights)[0]
    if name in ("forwards", "backs"):
        first = _first_receiver(sim, half, going, name)
        if first is not None:
            return Play(name, first)
        name = "snipe"
    return Play(name, None)


def can_pass_to(sim: SpatialSimulation, passer: PlayerAgent, reach: float = PASS_REACH_M) -> List[PlayerAgent]:
    """Everybody of his side who is behind him and close enough."""
    side = passer.team_side
    return [a for a in sim.state.free(side) if a is not passer
            and gained(side, a.x, passer.x) > BEHIND_M and distance(a.point, passer.point) < reach]


def _first_receiver(sim: SpatialSimulation, half: PlayerAgent, going: int, name: str) -> Optional[PlayerAgent]:
    can = can_pass_to(sim, half)
    if name == "backs":
        halves = [a for a in can if a.position is Position.FLY_HALF]
        return halves[0] if halves else nearest([a for a in can if a.position not in FORWARDS and (a.y - half.y) * going > 0], half.point)
    runners = [a for a in can if a.position in FORWARDS and (a.y - half.y) * going > 2 and distance(a.point, half.point) < 13]
    return who_sees_the_ball(sim, half.team_side, runners)


def who_sees_the_ball(sim: SpatialSimulation, side: str, agents: List[PlayerAgent]) -> Optional[PlayerAgent]:
    """One of them, by how often his position carries the ball."""
    if not agents:
        return None
    return sim.rng.choices(agents, [WORKLOAD[a.position].carries * sim.plans[side].looks_for(a) for a in agents])[0]


# -- the one with the ball ----------------------------------------------------------

def means_to_pass(sim: SpatialSimulation, play: OpenPlay) -> bool:
    """Decided once, when he gets the ball."""
    position = play.carrier.position
    chance = _PASSES_ON.get(position, _FORWARD_PASSES_ON) * (1 - 0.2 * sim.plans[play.side].attack_shape)
    if sim.plans[play.side].favourite == play.carrier.player.name:
        chance *= 0.7
    return sim.rng.random() < chance


def next_receiver(sim: SpatialSimulation, play: OpenPlay, reach: float = PASS_REACH_M) -> Optional[PlayerAgent]:
    """Somebody behind the ball and further out, or on any side once he is through."""
    carrier, side = play.carrier, play.side
    furthest_back = TOO_FAR_BACK_IN_LOOSE_PLAY_M if play.is_loose else TOO_FAR_BACK_M
    can, weights = [], []
    for agent in can_pass_to(sim, carrier, reach):
        out = (agent.y - carrier.y) * play.going
        if gained(side, agent.x, carrier.x) >= furthest_back or out < 2 and not (play.is_through(carrier) and out < -1):
            continue
        can.append(agent)
        joins_in = _JOINS_IN + _JOINS_THE_BACKS * max(0.0, -sim.plans[side].attack_shape) if agent.position is Position.FULLBACK else 1.0
        weights.append(sim.plans[side].looks_for(agent) * joins_in / (3 + distance(agent.point, carrier.point)))
    return sim.rng.choices(can, weights)[0] if can else None


def runs_onto_it(receiver: PlayerAgent) -> float:
    return WAITS_FOR_IT if receiver.position is Position.FLY_HALF else ONTO_A_PASS


def run_with_the_ball(sim: SpatialSimulation, play: OpenPlay) -> None:
    """Straight ahead, or where there is more room."""
    carrier, forward = play.carrier, FORWARD[play.side]
    others = [(a.x - carrier.x, a.y - carrier.y) for a in sim.state.free(OTHER[play.side])]
    best, least = (forward, 0.0), math.inf
    for along, across, detour in _ANGLES:
        dx, danger = along * forward, detour
        for x, y in others:
            ahead_of_him = x * dx + y * across
            if 0 < ahead_of_him < _SEES_M:
                beside = abs(x * across - y * dx)
                if beside < _GAP_M:
                    danger += (1 - beside / _GAP_M) * (1.3 - ahead_of_him / _SEES_M)
        if not 1.5 < carrier.y + across * 9 < FIELD_Y_MAX - 1.5:
            danger += 2
        if danger < least:
            best, least = (dx, across), danger
    effort = SPRINT if play.is_through(carrier) else BEFORE_A_PASS if play.passes_soon else INTO_CONTACT
    carrier.go((carrier.x + best[0] * 12, carrier.y + best[1] * 12), effort)


# -- everybody else -------------------------------------------------------------------

# For a pass somebody has to be behind the ball: by so much, and more the further away.
_BEHIND_THE_BALL_M, _BEHIND_BY_METRE = 1.5, 0.12


def support(sim: SpatialSimulation, play: OpenPlay) -> None:
    """The two nearest stay with the ball for the ruck that comes. The others run
    in their lanes, a little behind it, for a pass."""
    ball, side = play.runner, play.side
    others = [a for a in sim.state.free(side) if a is not ball]
    others.sort(key=lambda a: (a.x - ball.x) ** 2 + (a.y - ball.y) ** 2)
    for i, agent in enumerate(others[:2]):
        agent.go((ahead(side, ball.x, -1.8), ball.y + (1.3 if i else -1.3)), SPRINT)
    for agent in others[2:]:
        lane = play.lanes.get(agent)
        outside = (agent.y - ball.y) * play.going > 1.5
        if lane is not None and outside:
            behind = _BEHIND_THE_BALL_M + _BEHIND_BY_METRE * abs(agent.y - ball.y)
            agent.go((ahead(side, ball.x, -behind), lane), RUN)
        else:
            behind = 5.0 if gained(side, ball.x, agent.x) > -5.0 else -gained(side, ball.x, agent.x) * 0.8
            agent.go((ahead(side, ball.x, -behind), agent.y + (ball.y - agent.y) * 0.25), RUN if outside else JOG)
