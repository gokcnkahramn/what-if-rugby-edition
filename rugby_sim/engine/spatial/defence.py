"""What the side without the ball does: the nearest go for the ball, the others stay in
line in front of it and look after one opponent each, and somebody waits behind."""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, List

from ...models.position import Position
from . import contact
from .constants import FIELD_Y_MAX, MIDDLE_Y
from .phase import RUN, SPRINT
from .pitch import OTHER, ahead, between, gained, own_metres, room, x_at
from .player_agent import PlayerAgent
from .shapes import WINGS, leans
from .steering import meeting_point

if TYPE_CHECKING:
    from .open_play import OpenPlay
    from .simulation import SpatialSimulation

# From further back than this the line runs up to the place where the ball came from.
# Then it comes at this speed, and so far beyond it. A blitz is faster and comes
# further, a drift is slower and waits a little before it gets there.
RUNS_UP_M = 3.0
LINE_SPEED_MS, BLITZ_FASTER = 2.0, 0.3
COMES_UP_M, BLITZ_FURTHER_M, DRIFT_WAITS_M = 0.0, 3.0, 1.0
KEEPS_AHEAD_M = 2.0  # of the ball, once that has got further
# As the ball goes wide the line slides with it: so much of the way, less in a blitz.
SLIDES, BLITZ_SLIDES_LESS = 0.6, 0.2
# When nobody was ready everybody takes an opponent, and stands this far inside him.
INSIDE_M = 1.0
# This close he goes at the one with the ball, but under control.
CLOSE_M, GOES_AT_HIM = 4.5, 0.6
# So many go for the ball, and more once it is through the line.
GO_FOR_IT, GO_FOR_IT_AFTER_A_BREAK = 1, 6
# Now and then somebody in the line has gone for the wrong man, between equals. Then
# there is a gap right in front of the one who gets the pass. It happens to those who rush
# up more often than to those who wait and see.
FOOLED, FOOLED_FOR_S, BLITZ_FOOLED = 0.16, 1.0, 0.3
_GAP_AHEAD_M, _GAP_BESIDE_M = 9.0, 2.5
# How far from the ball the scrum-half and the full-back wait.
SWEEPS_M, WAITS_BACK_M = 14.0, 22.0
# A wing who waits for a kick comes up as the ball gets closer to him.
WING_WAITS_BACK = 0.45


def close_in(sim: SpatialSimulation, play: OpenPlay) -> None:
    ball, side = play.runner, OTHER[play.side]
    style = sim.plans[side].defensive_style
    line_speed = LINE_SPEED_MS * (1 + BLITZ_FASTER * style)
    free = sim.state.free(side)
    through = play.is_through(ball)
    meets = {agent: meeting_point(agent, ball) for agent in free if through or play.is_loose or agent not in play.deep}
    soonest = sorted(meets, key=lambda a: meets[a][0] if meets[a] else 99.0)[:GO_FOR_IT_AFTER_A_BREAK if through else GO_FOR_IT]
    for agent in soonest:
        _go_for_the_ball(play, agent, ball, meets[agent], line_speed)
    line = []
    for agent in free:
        if agent in soonest:
            continue
        if agent in play.deep and agent.position not in WINGS:
            _wait_deep(side, agent, ball)
        elif gained(play.side, agent.x, ball.x) > 0:
            _run_back(play, agent, ball)
        else:
            line.append(agent)
    _keep_the_line(sim, play, line, _how_far_up(play, ball, style), line_speed)


def fooled(sim: SpatialSimulation, receiver: PlayerAgent) -> None:
    """By a pass that has just been caught."""
    side = OTHER[receiver.team_side]
    chance = FOOLED * (1 + BLITZ_FOOLED * sim.plans[side].defensive_style)
    for agent in sim.state.free(side):
        in_front = 0 < gained(receiver.team_side, receiver.x, agent.x) < _GAP_AHEAD_M and abs(agent.y - receiver.y) < _GAP_BESIDE_M
        if in_front and sim.rng.random() < chance * (1 + contact.edge(sim, receiver, agent)):
            agent.down_until = sim.state.time + FOOLED_FOR_S


def _how_far_up(play: OpenPlay, ball: PlayerAgent, style: float) -> float:
    x = ahead(play.side, ball.x, KEEPS_AHEAD_M)
    if play.is_loose:
        return x
    further = style * (BLITZ_FURTHER_M if style > 0 else DRIFT_WAITS_M)
    gain_line = ahead(play.side, play.start[0], -COMES_UP_M - further)
    return max(x, gain_line) if play.side == "home" else min(x, gain_line)


def _keep_the_line(sim: SpatialSimulation, play: OpenPlay, line: List[PlayerAgent], x: float, line_speed: float) -> None:
    places = _lanes(sim, play, line) if play.holds else _opponents(sim, play, line)
    style = sim.plans[OTHER[play.side]].defensive_style
    for agent, y in places.items():
        at = ahead(play.side, x, leans(style, y - play.runner.y))
        if agent in play.deep:
            at = ahead(play.side, x, abs(y - play.runner.y) * WING_WAITS_BACK)
        # Across he may run faster than the line comes up.
        effort = RUN if abs(y - agent.y) > abs(at - agent.x) else _comes_up(play, agent, line_speed)
        agent.go((at, between(y, 2.0, FIELD_Y_MAX - 2.0)), effort)


def _lanes(sim: SpatialSimulation, play: OpenPlay, line: List[PlayerAgent]) -> Dict[PlayerAgent, float]:
    """Everybody stays in his lane, next to the same two as before, and the whole line
    slides. Who has just got up from the ruck covers the inside."""
    ball, going, start = play.runner, play.going, play.start[1]
    slides = SLIDES - BLITZ_SLIDES_LESS * sim.plans[OTHER[play.side]].defensive_style
    furthest = max(((y - start) * going for y in play.holds.values()), default=0.0)
    slide = min(max(0.0, (ball.y - start) * going) * slides, max(0.0, room(start, going) - 4.0 - furthest))
    places = {}
    for agent in line:
        lane = play.holds.get(agent)
        places[agent] = ball.y - 3.0 * going if lane is None else lane + slide * going
    return places


def _opponents(sim: SpatialSimulation, play: OpenPlay, line: List[PlayerAgent]) -> Dict[PlayerAgent, float]:
    """The one furthest out takes the opponent furthest out, and so on inwards. Who has
    nobody left stays just inside the ball."""
    ball, going = play.runner, play.going
    out = sorted((a.y for a in sim.state.free(play.side) if a is not ball and (a.y - ball.y) * going > 1.5), key=lambda y: y * going)
    places, inside = {}, 0
    for agent in sorted(line, key=lambda a: -a.y * going):
        if out:
            places[agent] = out.pop() - INSIDE_M * going
        else:
            inside += 1
            places[agent] = ball.y - 2.5 * inside * going
    return places


def _comes_up(play: OpenPlay, agent: PlayerAgent, line_speed: float) -> float:
    """How fast, as a part of his top speed."""
    back = gained(play.side, play.start[0], agent.x)
    return RUN if back > RUNS_UP_M else min(1.0, line_speed / agent.speed_ms())


def _go_for_the_ball(play: OpenPlay, agent: PlayerAgent, ball: PlayerAgent, meets, line_speed: float) -> None:
    seconds, point = meets or (3.0, (ahead(play.side, ball.x, 12.0), ball.y))
    if seconds > 3.0:
        point = ball.x + ball.vx * 3, ball.y + ball.vy * 3
    close = abs(agent.x - ball.x) + abs(agent.y - ball.y) < CLOSE_M
    if play.is_loose or play.is_through(ball) or gained(play.side, agent.x, ball.x) > 0:
        agent.go(point, SPRINT)
    elif close:
        agent.go(point, GOES_AT_HIM)
    else:
        agent.go(point, _comes_up(play, agent, line_speed))


def _run_back(play: OpenPlay, agent: PlayerAgent, ball: PlayerAgent) -> None:
    """The ball is past him: back to between it and his own posts."""
    side = agent.team_side
    x = x_at(side, max(1.0, own_metres(side, ball.x) - 7.0))
    agent.go((x, ball.y + (MIDDLE_Y - ball.y) * 0.3), SPRINT if play.is_through(ball) else RUN)


def _wait_deep(side: str, agent: PlayerAgent, ball: PlayerAgent) -> None:
    """The full-back far away, the scrum-half right behind the line."""
    metres = own_metres(side, ball.x)
    sweeps = agent.position is Position.SCRUM_HALF
    away = min(SWEEPS_M if sweeps else WAITS_BACK_M, metres * 0.45)
    y = ball.y if sweeps else agent.y + between(ball.y - agent.y, -12.0, 12.0) * 0.5
    agent.go((x_at(side, metres - away), y), RUN)
