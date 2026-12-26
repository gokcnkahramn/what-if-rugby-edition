"""Tactical (box/clearance) kicking - Phase 5.

Scope: ONE simple kick type - a territorial box/clearance kick a pressured
carrier deep in their own territory may choose instead of passing or
carrying. No conversions/penalty kicks/drop goals/restarts (those involve
scoring, out of scope until a later phase).

The ball travels in a straight line upfield (a simplification - no real
trajectory/hang-time physics) to a landing point, then a simple contest
(real `Attributes.aerial`/`kicking_game`) between the chasing kicker's side
and the receiving side's nearest back decides who recovers it.
"""

from __future__ import annotations

import math
import random
from typing import List, Optional

from .match_state import SpatialMatchState
from .player_agent import PlayerAgent, form_adjusted

KICK_OWN_TERRITORY_THRESHOLD_M = 45.0  # kicker must be within this of their own try line
KICK_PRESSURE_RANGE_M = 8.0  # a defender this close counts as pressuring the kicker
# Phase 5.5: lowered from 0.15 - kicks were firing almost every time a
# carrier was pressured deep in their own territory (observed ~8 kicks in a
# 90s run), reading as far too trigger-happy for a tactical option that
# should be occasional, not a default reflex under any pressure.
# Phase 8 calibration: a full 80-minute baseline run (seeds 1-5) still showed
# ~243-264 kicks/match at 0.03 - real top-level matches see roughly 35-45
# kicks PER TEAM (~70-90 combined). Reduced further, ~2.7x.
# Phase 8 deep calibration R2 (2026-12-19): after the defensive-line sign fix
# (see utility_ai.py's `_decide_defender`), a re-run at 0.011 still showed
# 111-167/match - still above the ~70-90 combined target. A cut to 0.0075
# overshot the other way (23-69/match, undershooting the target) once
# combined with the sign fix's own effect on how often a carrier is actually
# "under pressure deep in own territory" (the kick trigger's own gate) -
# nudged back up partway.
KICK_CHANCE_PER_TICK = 0.009
KICK_DISTANCE_M = 35.0

KICK_CHASER_ADVANTAGE = 5.0
KICK_RECOVERY_LOSS_LOGISTIC_SCALE = 14.0
KICK_RECOVERY_LOSS_CHANCE_MIN = 0.2
KICK_RECOVERY_LOSS_CHANCE_MAX = 0.6


def _attack_direction(team_side: str) -> int:
    return 1 if team_side == "home" else -1


def _distance(a: PlayerAgent, b: PlayerAgent) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def _own_try_line_distance(carrier: PlayerAgent) -> float:
    from .constants import AWAY_TRY_LINE_X, HOME_TRY_LINE_X

    if carrier.team_side == "home":
        return carrier.x - HOME_TRY_LINE_X
    return AWAY_TRY_LINE_X - carrier.x


# Wired in the recent rules-compliance pass: `kick_style` (the manager's
# "grubber"/"chip"/"cross_field"/"box_kick" preference, `team_tactics.py`'s
# `KICK_STYLE_CHOICES`) was picked in the UI but read nowhere in this engine -
# a real but narrowly
# scoped wiring, consistent with this module's own single-kick-type scope
# (no new trajectory/physics system): the style now biases HOW this one kick
# plays out (distance, landing width, and the chasing-vs-receiving aerial
# contest), not just whether a kick happens at all (`kick_tendency` already
# covered that axis). "box_kick" - this engine's one modeled kick type - also
# gets the same frequency boost `match_engine.py`'s own `_kick_style_boost`
# gives a matching preference, on top of the distance/recovery differentiation
# every style gets.
KICK_STYLE_DISTANCE_M = {
    "box_kick": KICK_DISTANCE_M,
    "grubber": 18.0,
    "chip": 12.0,
    "cross_field": 30.0,
}
KICK_STYLE_FREQUENCY_BOOST = 1.4
KICK_STYLE_CHASER_ADVANTAGE_DELTA = {
    "box_kick": 0.0,
    "grubber": 4.0,
    "chip": 3.0,
    "cross_field": -2.0,
}


def should_consider_kick(
    state: SpatialMatchState,
    carrier: PlayerAgent,
    rng: random.Random,
    kick_tendency: float = 0.0,
    kick_style: str = "auto",
) -> bool:
    """`kick_tendency` (Phase 7, see `team_tactics.py`): a team's own
    [-1, 1] kick-tendency tactic scales this engine's single kick type's
    per-tick chance - "kick_heavy" (+1) roughly doubles it, "ball_in_hand"
    (-1) roughly halves it, mirroring `match_engine.py`'s own kick-tendency
    axis applying a real, bounded multiplier rather than a hard switch.

    `kick_style`: "box_kick" is the only style that
    exactly matches this engine's single implemented kick type, so choosing
    it gets the same real frequency boost `match_engine.py`'s own matching-
    preference boost gives; the other three styles don't change HOW OFTEN a
    kick is considered (that stays `kick_tendency`'s job), only what happens
    once one is - see `compute_landing_point`/`resolve_kick_recovery`."""
    if _own_try_line_distance(carrier) > KICK_OWN_TERRITORY_THRESHOLD_M:
        return False
    defending_side = "away" if carrier.team_side == "home" else "home"
    defenders = state.active_agents_for(defending_side)
    if not defenders:
        return False
    nearest = min(_distance(carrier, d) for d in defenders)
    if nearest > KICK_PRESSURE_RANGE_M:
        return False
    multiplier = max(0.4, min(2.0, 1.0 + kick_tendency))
    if kick_style == "box_kick":
        multiplier *= KICK_STYLE_FREQUENCY_BOOST
    return rng.random() < KICK_CHANCE_PER_TICK * multiplier


def compute_landing_point(state: SpatialMatchState, carrier: PlayerAgent, kick_style: str = "auto") -> tuple:
    from .constants import FIELD_X_MAX, FIELD_X_MIN, FIELD_Y_MAX, FIELD_Y_MIN

    direction = _attack_direction(carrier.team_side)
    distance = KICK_STYLE_DISTANCE_M.get(kick_style, KICK_DISTANCE_M)
    landing_x = carrier.x + direction * distance
    landing_x = max(FIELD_X_MIN, min(FIELD_X_MAX, landing_x))

    landing_y = carrier.y
    if kick_style == "cross_field":
        # A real diagonal kick-pass toward whichever touchline is further
        # from the carrier's current position - the wide channel a cross-
        # field kick is actually aimed at in real rugby, not just a longer
        # version of the same straight kick.
        landing_y = FIELD_Y_MAX if carrier.y < (FIELD_Y_MIN + FIELD_Y_MAX) / 2 else FIELD_Y_MIN

    return (landing_x, landing_y)


def resolve_kick_recovery(
    landing_point: tuple,
    kicking_side_chasers: List[PlayerAgent],
    receiving_side_agents: List[PlayerAgent],
    rng: random.Random,
    kick_style: str = "auto",
) -> dict:
    """Resolve who recovers a chased kick. Returns
    {"outcome": "kicking_team_recovers" | "receiving_team_recovers",
     "receiver": PlayerAgent | None}.

    `kick_style`: shifts `KICK_CHASER_ADVANTAGE` per
    style - a low/bouncing grubber or chip is genuinely harder for a back to
    field cleanly than a high, well-flighted box kick (real rugby), while a
    long cross-field ball gives the defense more time to realign and
    therefore less chasing advantage.
    """
    nearest_chaser = min(kicking_side_chasers, key=lambda a: math.hypot(a.x - landing_point[0], a.y - landing_point[1])) if kicking_side_chasers else None
    nearest_receiver = min(receiving_side_agents, key=lambda a: math.hypot(a.x - landing_point[0], a.y - landing_point[1])) if receiving_side_agents else None

    chaser_power = form_adjusted(nearest_chaser, nearest_chaser.player.attributes.aerial) if nearest_chaser is not None else 0.0
    receiver_power = form_adjusted(nearest_receiver, nearest_receiver.player.attributes.aerial) if nearest_receiver is not None else 50.0

    chaser_advantage = KICK_CHASER_ADVANTAGE + KICK_STYLE_CHASER_ADVANTAGE_DELTA.get(kick_style, 0.0)
    diff = chaser_power - receiver_power - chaser_advantage
    # "loss_chance" here means the chance the RECEIVING team fails to claim it cleanly.
    receiving_loss_chance = 1.0 / (1.0 + math.exp(diff / KICK_RECOVERY_LOSS_LOGISTIC_SCALE))
    receiving_loss_chance = max(KICK_RECOVERY_LOSS_CHANCE_MIN, min(KICK_RECOVERY_LOSS_CHANCE_MAX, receiving_loss_chance))

    if rng.random() < receiving_loss_chance:
        return {"outcome": "kicking_team_recovers", "receiver": nearest_chaser}
    return {"outcome": "receiving_team_recovers", "receiver": nearest_receiver}
