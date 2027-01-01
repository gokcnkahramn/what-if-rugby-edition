"""One player with the ball, and the ones who want to stop him."""

from __future__ import annotations

from typing import TYPE_CHECKING, List

from ...models.position import FORWARDS
from . import mistakes, penalties, scoring
from .movement import TIRES_PER_CONTACT, tire
from .pitch import OTHER, ahead, between, distance, nearer_touchline, to_go
from .player_agent import PlayerAgent
from .steering import nearest

if TYPE_CHECKING:
    from .open_play import OpenPlay
    from .simulation import SpatialSimulation

# A tackler gets hold of him this close. From further away he can still dive for the
# ankles, if he won't get any closer; that goes wrong so many times as often.
REACH_M, DIVES_M, DIVE_MISSES = 1.2, 1.9, 2.6
HELP_M = 2.4  # a second tackler this close joins in

# How much it counts that the one with the ball is better than the one who wants
# to stop him, or the other way round.
ABILITY_COUNTS = 1.4
# Chance that a tackle is missed, between equals.
MISSED = 0.12
ALONE, HELPED = 1.25, 0.7
BLITZ_MISSES = 0.12
BEATEN_FOR_S = 1.8
KEEPS_OF_HIS_SPEED = 0.8  # after he has shaken somebody off

# Metres he still makes with somebody hanging on him, and the part of them that is left
# if there are two.
AFTER_CONTACT_M, AFTER_CONTACT_SPREAD_M, WITH_TWO = 2.2, 1.3, 0.6
# What else can come of a tackle, per tackle made.
SHARED, SHARED_BY_A_BACK = 0.85, 0.35  # somebody close by gets a tackle as well
HIGH_TACKLE = 0.013
KNOCK_ON = 0.036
OFFLOAD = 0.075
MAUL = 0.012
HELD_UP = 0.3  # over the line, but the ball can't be grounded
# So close to the touchline he is often pushed over it.
PUSHED_OUT_M, PUSHED_OUT = 4.0, 0.4


def edge(sim: SpatialSimulation, carrier: PlayerAgent, tackler: PlayerAgent) -> float:
    """Mostly -1 to 1: how far the one with the ball is ahead of the other, with
    what the plans of both sides are worth."""
    points = sim.day.rating(carrier, "attack") - sim.day.rating(tackler, "tackling") + sim.plans.pay(carrier.team_side)
    return between(points / 100 * ABILITY_COUNTS, -0.9, 1.5)


def gets_there(tackler: PlayerAgent, carrier: PlayerAgent, away: float) -> bool:
    """He is close enough, or as close as he will ever be."""
    if away <= REACH_M:
        return True
    if away > DIVES_M:
        return False
    closing = (tackler.x - carrier.x) * (tackler.vx - carrier.vx) + (tackler.y - carrier.y) * (tackler.vy - carrier.vy)
    return closing >= 0


def tackle(sim: SpatialSimulation, play: OpenPlay, tackler: PlayerAgent, away: float) -> None:
    """`tackler` tries to stop the one with the ball, from `away` metres."""
    carrier, rng = play.carrier, sim.rng
    others = [a for a in sim.state.free(tackler.team_side) if a is not tackler and distance(a.point, carrier.point) <= HELP_M]
    better = edge(sim, carrier, tackler)
    for agent in (carrier, tackler):
        tire(agent, TIRES_PER_CONTACT)
    blitz = sim.plans[tackler.team_side].defensive_style
    missed = MISSED * (1 + better) * (HELPED if others else ALONE) * (1 + blitz * BLITZ_MISSES)
    if rng.random() < (missed if away <= REACH_M else missed * DIVE_MISSES):
        _shaken_off(sim, carrier, tackler)
        return
    sim.box.note(tackler, tackles_made=1)
    helper = nearest(others, carrier.point)
    if helper is not None and rng.random() < (SHARED if helper.position in FORWARDS else SHARED_BY_A_BACK):
        sim.box.note(helper, tackles_made=1)
    _brought_down(sim, play, tackler, others, better)


def _shaken_off(sim: SpatialSimulation, carrier: PlayerAgent, tackler: PlayerAgent) -> None:
    sim.box.note(tackler, tackles_missed=1)
    sim.box.note(carrier, defenders_beaten=1)
    tackler.down_until = sim.state.time + BEATEN_FOR_S
    tackler.stop()
    carrier.vx *= KEEPS_OF_HIS_SPEED
    carrier.vy *= KEEPS_OF_HIS_SPEED


def _brought_down(sim: SpatialSimulation, play: OpenPlay, tackler: PlayerAgent, others: List[PlayerAgent],
                  better: float) -> None:
    carrier, side, rng = play.carrier, play.side, sim.rng
    metres = max(0.0, rng.gauss(AFTER_CONTACT_M + 0.8 * better, AFTER_CONTACT_SPREAD_M)) * (WITH_TWO if others else 1.0)
    end = ahead(side, carrier.x, metres), carrier.y
    over = to_go(side, end[0]) <= 0
    play.ends_run(sim, end[0])
    if over:
        if rng.random() < (HELD_UP if others else HELD_UP / 3):
            sim.next.drop_out(OTHER[side], from_the_22=False)
        else:
            scoring.score_try(sim, carrier)
        return
    if abs(end[1] - nearer_touchline(end[1])) < PUSHED_OUT_M and rng.random() < PUSHED_OUT:
        sim.story.tell("into_touch", side, carrier, tackler)
        sim.next.lineout(OTHER[side], end)
        return
    if penalties.high_tackle(sim, tackler, end, HIGH_TACKLE):
        if sim.phase is not play:
            return
    elif rng.random() < KNOCK_ON * mistakes.clumsiness(sim, carrier):
        mistakes.knock_on(sim, carrier, end)
        return
    elif rng.random() < OFFLOAD * sim.day.ability(carrier, carrier.player.attributes.offload) / 50 and play.offloads(sim):
        return
    play.goes_to_ground(sim, end, tackler, maul=rng.random() < MAUL)
