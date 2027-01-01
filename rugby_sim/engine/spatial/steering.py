"""How a player gets from where he is to where he is going."""

from __future__ import annotations

import math
from operator import attrgetter
from typing import Iterable, Optional

from .pitch import Point
from .player_agent import PlayerAgent

ACCELERATION = 7.0  # m/s2
SLOWS_DOWN_FOR_S = 0.4  # the last moments before he arrives
CLOSE_ENOUGH_M = 0.05
# Players on their feet keep this far apart. It is less than an arm's length, so
# a tackler still gets there.
APART_M = 0.9

_BY_X = attrgetter("x")


def run(agent: PlayerAgent, dt: float) -> float:
    """One step towards his target. Returns the metres he ran."""
    target = agent.target or agent.point
    to_x, to_y = target[0] - agent.x, target[1] - agent.y
    distance = math.hypot(to_x, to_y)
    want_x = want_y = 0.0
    if distance > CLOSE_ENOUGH_M:
        speed = min(agent.speed_ms() * agent.effort, distance / SLOWS_DOWN_FOR_S)
        want_x, want_y = to_x / distance * speed, to_y / distance * speed
    change_x, change_y = want_x - agent.vx, want_y - agent.vy
    change, most = math.hypot(change_x, change_y), ACCELERATION * dt
    if change > most:
        change_x, change_y = change_x * most / change, change_y * most / change
    agent.vx += change_x
    agent.vy += change_y
    agent.x += agent.vx * dt
    agent.y += agent.vy * dt
    return math.hypot(agent.vx, agent.vy) * dt


def keep_apart(agents: Iterable[PlayerAgent]) -> None:
    """Pushes those apart who have come too close. Sorted by x, everybody only
    has to look at the few next to him."""
    row = sorted((a for a in agents if a.on_field and not a.bound), key=_BY_X)
    for i, one in enumerate(row):
        for other in row[i + 1:i + 9]:
            dx = other.x - one.x
            if dx >= APART_M:
                break
            dy = other.y - one.y
            distance = math.hypot(dx, dy)
            if distance >= APART_M:
                continue
            push = (APART_M - distance) / 4
            if distance < 1e-6:
                one.y -= push
                other.y += push
                continue
            one.x -= dx / distance * push
            one.y -= dy / distance * push
            other.x += dx / distance * push
            other.y += dy / distance * push


def meeting_point(chaser: PlayerAgent, runner: PlayerAgent) -> Optional[tuple]:
    """(seconds, point) for the earliest moment at which one can get to the
    other, if that one runs on as now. None if he never does."""
    to_x, to_y = runner.x - chaser.x, runner.y - chaser.y
    speed = chaser.speed_ms()
    a = runner.vx ** 2 + runner.vy ** 2 - speed ** 2
    b = 2 * (to_x * runner.vx + to_y * runner.vy)
    c = to_x ** 2 + to_y ** 2
    if abs(a) < 1e-6:
        seconds = -c / b if b < -1e-6 else None
    else:
        root = b * b - 4 * a * c
        if root < 0:
            return None
        root = math.sqrt(root)
        found = [t for t in ((-b - root) / (2 * a), (-b + root) / (2 * a)) if t >= 0]
        seconds = min(found, default=None)
    if seconds is None:
        return None
    return seconds, (runner.x + runner.vx * seconds, runner.y + runner.vy * seconds)


def nearest(agents: Iterable[PlayerAgent], point: Point) -> Optional[PlayerAgent]:
    x, y = point
    return min(agents, key=lambda a: (a.x - x) ** 2 + (a.y - y) ** 2, default=None)
