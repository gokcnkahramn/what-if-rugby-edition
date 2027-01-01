"""Kicks from hand: when a side kicks, which kick it takes and where that goes. What
happens while the ball is in the air is in `kicks.py`."""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, NamedTuple, Optional, Sequence, Tuple

from ...models.position import Position
from ..rules.goal_kicks import tries_a_drop_goal
from . import attack
from .constants import FIELD_Y_MAX
from .pitch import (
    OTHER, Point, ahead, angle_to_posts, between, distance, in_own_22, nearer_touchline, own_metres, room, to_go,
)
from .player_agent import PlayerAgent
from .steering import nearest

if TYPE_CHECKING:
    from .open_play import OpenPlay
    from .simulation import SpatialSimulation


class Kick(NamedTuple):
    metres: float  # up the field, by an ordinary kicker
    spread: float
    hang_s: float


KICKS: Dict[str, Kick] = {
    "box_kick": Kick(25, 4, 3.9),
    "long": Kick(42, 6, 3.4),
    "touch": Kick(33, 6, 2.4),
    "grubber": Kick(13, 4, 1.6),
    "chip": Kick(14, 3, 1.9),
    "cross_field": Kick(14, 5, 2.8),
}

# How often a side kicks the ball it has won at a ruck, by the metres from its
# own line; in between it goes from one to the next.
_KICKS_FROM: Sequence[Tuple[float, float]] = ((0, 0.72), (22, 0.66), (32, 0.48), (45, 0.34), (55, 0.20), (70, 0.07), (100, 0.03))
TENDENCY_COUNTS = 0.5
# Which kick: out of trouble, to win ground, or behind the defence.
_OUT = {"touch": 0.46, "box_kick": 0.42, "long": 0.12}
_GROUND = {"box_kick": 0.54, "long": 0.27, "touch": 0.19}
_BEHIND_THEM = {"grubber": 0.30, "chip": 0.20, "cross_field": 0.30, "box_kick": 0.20}
# How often somebody who has caught a kick sends the ball back, if he has time.
KICKS_BACK, KICKS_BACK_FROM_THE_22, HAS_TIME_M = 0.62, 0.75, 6.0
_BACK = {"long": 0.62, "touch": 0.28, "box_kick": 0.10}

# From where somebody can drop a goal: metres to the line, and degrees to the side.
DROP_GOAL_FROM_M, DROP_GOAL_ANGLE = (7, 38), 35

KICKER_WITHIN_M = 25.0
FINDS_TOUCH = 0.62  # with a kick that has to bounce first
SKILL_COUNTS_M = 0.14  # metres for a point of ability
ORDINARY_KICKER = 60


def _wants_to(sim: SpatialSimulation, side: str, x: float) -> float:
    metres = between(own_metres(side, x), 0, 100)
    for (start, low), (end, high) in zip(_KICKS_FROM, _KICKS_FROM[1:]):
        if metres <= end:
            chance = low + (high - low) * (metres - start) / (end - start)
            return chance * (1 + TENDENCY_COUNTS * sim.plans[side].kick_tendency)
    return 0.0


def _one_of(sim: SpatialSimulation, side: str, chances: Dict[str, float]) -> str:
    return sim.rng.choices(list(chances), [c * sim.plans[side].likes_kick(kind) for kind, c in chances.items()])[0]


def _sees_the_posts(sim: SpatialSimulation, side: str, ball: Point) -> bool:
    """Does this side go for a drop goal now?"""
    nearest_m, furthest_m = DROP_GOAL_FROM_M
    if not nearest_m <= to_go(side, ball[0]) <= furthest_m or angle_to_posts(side, ball) > DROP_GOAL_ANGLE:
        return False
    liked = sim.plans[side].kick_style == "drop_goal"
    return sim.rng.random() < tries_a_drop_goal(sim.state.minutes, sim.state.lead(side), liked)


def at_a_ruck(sim: SpatialSimulation, side: str, ball: Point) -> Optional[str]:
    """The kick a side takes from here, or None if it keeps the ball."""
    if _sees_the_posts(sim, side, ball):
        return "drop_goal"
    if sim.periods.time_is_up:
        return "touch" if sim.periods.happy_with_it(side) else None
    if sim.rng.random() >= _wants_to(sim, side, ball[0]):
        return None
    metres = own_metres(side, ball[0])
    return _one_of(sim, side, _OUT if metres < 25 else _GROUND if metres < 55 else _BEHIND_THEM)


def as_a_play(sim: SpatialSimulation, half: PlayerAgent, kind: Optional[str]) -> Optional[attack.Play]:
    """`half` has the ball, and his side wants this kick: a box kick he takes himself, for
    any other he passes to the fly-half. None if there is no kick, or nobody for a drop goal."""
    if kind is None:
        return None
    if kind != "box_kick":
        kickers = [a for a in attack.can_pass_to(sim, half, KICKER_WITHIN_M) if a.position is Position.FLY_HALF]
        if kickers:
            return attack.Play("kick", kickers[0], kind)
    return None if kind == "drop_goal" else attack.Play("kick", None, "box_kick")


def means_to(sim: SpatialSimulation, play: OpenPlay) -> Optional[str]:
    """The kick that somebody who gets the ball in open play has in mind."""
    if play.play is not None and play.play.kick and play.carrier is play.play.first:
        return play.play.kick
    if not play.is_loose or play.carrier.point != play.start or own_metres(play.side, play.start[0]) > 60:
        return None
    opponent = nearest(sim.state.free(OTHER[play.side]), play.start)
    if opponent is None or distance(opponent.point, play.start) < HAS_TIME_M:
        return None
    chance = KICKS_BACK_FROM_THE_22 if in_own_22(play.side, play.start[0]) else KICKS_BACK
    if sim.rng.random() < chance * (1 + TENDENCY_COUNTS * sim.plans[play.side].kick_tendency):
        return _one_of(sim, play.side, _BACK)
    return None


def kick(sim: SpatialSimulation, kicker: PlayerAgent, kind: str) -> None:
    """He kicks the ball from where he is."""
    if kind == "drop_goal":
        sim.next.drop_goal(kicker)
        return
    side, start = kicker.team_side, kicker.point
    shape, rng = KICKS[kind], sim.rng
    skill = sim.day.ability(kicker, kicker.player.attributes.kicking_game)
    metres = max(5.0, rng.gauss(shape.metres + (skill - ORDINARY_KICKER) * SKILL_COUNTS_M, shape.spread))
    metres = min(metres, to_go(side, start[0]) + 6)
    y, goes_out = _across(sim, side, kind, start)
    sim.box.note(kicker, kicks=1)
    sim.next.kick(kicker, kind, start, (ahead(side, start[0], metres), y), shape.hang_s * (0.85 + metres / shape.metres * 0.15),
                  goes_out=goes_out)


def _across(sim: SpatialSimulation, side: str, kind: str, start: Point) -> tuple:
    """Where it comes down across the pitch, and whether it goes into touch."""
    rng, y = sim.rng, start[1]
    edge = nearer_touchline(y)
    way = 1 if edge else -1
    if kind == "touch":
        goes_out = rng.random() < (0.93 if in_own_22(side, start[0]) else FINDS_TOUCH)
        return edge - way * (0 if goes_out else rng.uniform(4, 10)), goes_out
    if kind == "box_kick":
        return between(y + way * rng.uniform(-3, 7), 4, FIELD_Y_MAX - 4), False
    if kind == "cross_field":
        far = -1 if room(y, -1) > room(y, 1) else 1
        return between(y + far * rng.gauss(30, 5), 3, FIELD_Y_MAX - 3), False
    if kind == "long":
        return between(rng.uniform(8, FIELD_Y_MAX - 8) * 0.6 + y * 0.4, 5, FIELD_Y_MAX - 5), False
    return between(y + rng.uniform(-7, 7), 3, FIELD_Y_MAX - 3), False
