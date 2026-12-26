"""Passing mechanics - Phase 3 (+Phase 6 backlog #7: brief flight, no teleport).

A carrier under defensive pressure may choose to pass to a supporting
teammate. The ball briefly travels (see `PASS_SPEED_MPS`) from the passer's
position to the receiver's position at throw time, rather than teleporting
instantly - much shorter than a kick's flight, but real (interpolated each
tick in `simulation.py`, not just a cosmetic delay).

Legality: only backward-or-level passes (relative to the attacking
direction) are considered - an attempt that would require throwing the ball
forward is never selected, so no illegal-forward-pass events can occur by
construction. This is Phase 3's whole "law compliance" scope; full
offside/advantage/penalty consequences are Phase 6.
"""

from __future__ import annotations

import random
from typing import List, Optional

from .match_state import SpatialMatchState
from .player_agent import PlayerAgent, form_adjusted
from .player_states import PlayerState

PASS_PRESSURE_RANGE_M = 4.5  # a defender this close counts as "pressuring" the carrier
PASS_MAX_RANGE_M = 32.0  # won't consider a teammate further than this as a target
# Phase 8 deep calibration R3 (2026-12-19): the ORIGINAL problem wasn't really
# this constant's value - it was the MODEL. A per-tick independent roll at
# 15Hz means a sustained pressure episode gets ~15 independent rolls every
# second; even a modest per-tick chance compounds into a near-certainty
# within a second or two (1-0.88^15 ~= 85% within 1s at the old 0.12). Real
# players don't re-decide whether to pass 15 times a second - they read a
# phase of play and commit to one decision, then re-assess a beat later if
# the situation hasn't resolved. `maybe_execute_pass` now only evaluates this
# roll once per `PASS_DECISION_INTERVAL_S` while continuously pressured (see
# `SpatialMatchState.pass_decision_at`), reset to a fresh decision the moment
# the carrier drops out of pressure range. This is a genuine mechanism change
# (decision CADENCE), not another constant nudge on the same broken model -
# a cut to the OLD per-tick constant (0.12 -> 0.015) was tried in the prior
# round and reverted for regressing the try rate; this round's fix instead
# changes how often the decision is even asked, while using a per-DECISION
# chance high enough that a genuinely pressured carrier still usually does
# eventually pass (rugby's actual behaviour), just not 15x/second.
PASS_DECISION_INTERVAL_S = 0.6  # a pressured carrier re-evaluates pass-or-carry roughly this often, not every tick
PASS_CHANCE_PER_TICK = 0.3  # chance, per DECISION (see PASS_DECISION_INTERVAL_S), a pressured carrier opts to pass
PASS_SPEED_MPS = 24.0  # a thrown rugby pass is fast; this keeps most passes well under half a second
PASS_MIN_DURATION_S = 0.15
PASS_MAX_DURATION_S = 0.4
# Movement-realism fix (Phase 4): pure "nearest legal teammate" almost always
# picked a tight forward a few metres away, so the ball never reached wide
# backs even though they're legal, in-range targets - passes looked like they
# never left a narrow central column. This weight trades a bit of proximity
# preference for width, without ever violating the backward/in-range legality
# check above.
PASS_WIDTH_PREFERENCE = 0.6
# Phase 6.9: when the lane directly ahead is genuinely open, a pressured
# carrier should meaningfully prefer to keep running rather than pass away
# under light/no real pressure - this scales the per-tick pass chance down
# as `openness` (0..1, see `spatial_awareness.lane_openness`) rises.
#
# Fix round (2026-12-19, user-reported "open lane but still didn't run"):
# the original LINEAR suppression (`1 - 0.85*openness`) still left a fully
# open lane (openness=1.0) with 15% of the base per-tick chance - at
# PASS_CHANCE_PER_TICK=0.12 that's a 1.8% roll EVERY tick, which compounds
# over a few seconds (15Hz) into a very real chance of passing away a wide-
# open lane purely by bad luck. Squaring the remaining-openness term makes
# the suppression much steeper at the high end (openness=1.0 -> ~0, 0.7 ->
# 9% of base, 0.5 -> 25% of base) while leaving a genuinely contested lane
# (openness close to 0) basically unaffected - a real open lane should
# almost never be passed away, not just "less often".
OPEN_LANE_PASS_SUPPRESSION_FLOOR = 0.03
# Extra width-preference bonus applied only to candidates on the detected
# overlap side (see `spatial_awareness.overlap_side`) - on top of the
# existing generic width preference above, this makes the AI more
# deliberately exploit a genuine numbers-up situation rather than treating
# every lateral option as equally attractive.
OVERLAP_TARGET_BONUS = 0.8

# Phase 8 R4 diagnostic fix: see `SpatialMatchState.last_passer_name`'s
# comment - a genuine, evidenced anti-ping-pong rule. Only refuses the
# immediate pass-BACK to the player who just threw it to you; it does not
# limit passing to anyone else, so a real phase (ball moving through 2+
# different teammates) is completely unaffected.
PASS_BACK_COOLDOWN_S = 4.0


# Phase 8 deep calibration R3: a real, common scrum-producing mechanism this
# engine never had - a dropped forward pass reception (a "knock-on"). Scaled
# by the real `handling` attribute (not invented): a poor handler drops a
# meaningfully higher share of receptions than an elite one. This is checked
# once per completed pass in `simulation.py`'s `_resolve_pass` (not here -
# this module only has the chance FORMULA, the actual scrum-awarding happens
# where the receiver's catch would otherwise be finalized).
KNOCK_ON_BASE_CHANCE = 0.025
KNOCK_ON_HANDLING_SCALE = 0.00022  # chance lost per handling point above 0
KNOCK_ON_MIN_CHANCE = 0.003
KNOCK_ON_MAX_CHANCE = 0.025


def knock_on_chance(receiver: PlayerAgent) -> float:
    handling = form_adjusted(receiver, receiver.player.attributes.handling)
    chance = KNOCK_ON_BASE_CHANCE - handling * KNOCK_ON_HANDLING_SCALE
    return max(KNOCK_ON_MIN_CHANCE, min(KNOCK_ON_MAX_CHANCE, chance))


def _attack_direction(team_side: str) -> int:
    return 1 if team_side == "home" else -1


def _distance(a: PlayerAgent, b: PlayerAgent) -> float:
    return ((a.x - b.x) ** 2 + (a.y - b.y) ** 2) ** 0.5


def nearest_defender_distance(state: SpatialMatchState, carrier: PlayerAgent) -> Optional[float]:
    defending_side = "away" if carrier.team_side == "home" else "home"
    defenders = state.active_agents_for(defending_side)
    if not defenders:
        return None
    return min(_distance(carrier, d) for d in defenders)


FAVORED_PLAYER_SCORE_BONUS = 14.0


def select_pass_target(
    state: SpatialMatchState, carrier: PlayerAgent, overlap: int = 0, favored_player: Optional[str] = None
) -> Optional[PlayerAgent]:
    """Pick the best legal (backward-or-level) teammate within range, or None.

    `overlap` (Phase 6.9, see `spatial_awareness.overlap_side`): +1/-1 if a
    genuine numerical advantage exists above/below the ball, 0 otherwise -
    candidates on that side get an extra width-preference bonus so a real
    overlap is more deliberately exploited, not just treated as one more
    lateral option among equals.
    """
    direction = _attack_direction(carrier.team_side)
    teammates = [a for a in state.active_agents_for(carrier.team_side) if a is not carrier]

    candidates: List[PlayerAgent] = []
    for mate in teammates:
        # Legal pass: the receiver must not be further forward (along the
        # attacking direction) than the carrier - i.e. backward or level only.
        if direction > 0 and mate.x > carrier.x:
            continue
        if direction < 0 and mate.x < carrier.x:
            continue
        dist = _distance(carrier, mate)
        if dist <= PASS_MAX_RANGE_M:
            candidates.append(mate)

    if not candidates:
        return None

    # Anti-ping-pong: refuse an immediate pass back to whoever just passed
    # YOU the ball, unless they're the only legal option (real rugby allows
    # it in a genuine desperation case, but it shouldn't be the default).
    if (
        len(candidates) > 1
        and state.last_passer_name is not None
        and state.last_pass_time is not None
        and (state.clock_seconds - state.last_pass_time) < PASS_BACK_COOLDOWN_S
    ):
        filtered = [c for c in candidates if c.player.name != state.last_passer_name]
        if filtered:
            candidates = filtered

    def _score(mate: PlayerAgent) -> float:
        width = abs(mate.y - carrier.y)
        score = _distance(carrier, mate) - PASS_WIDTH_PREFERENCE * width
        if overlap != 0:
            side_sign = 1 if mate.y >= carrier.y else -1
            if side_sign == overlap:
                score -= OVERLAP_TARGET_BONUS * width
        # Phase 7: a manager's "favor this player" tactic (see
        # `team_tactics.py`'s `favored_player`) - a bounded, additive nudge
        # comparable in spirit to `match_engine.py`'s own
        # `FAVORED_PLAYER_WEIGHT_BOOST`, not a guarantee (the candidate still
        # has to already be a legal, in-range target).
        if favored_player is not None and mate.player.name == favored_player:
            score -= FAVORED_PLAYER_SCORE_BONUS
        return score

    return min(candidates, key=_score)


def maybe_execute_pass(
    state: SpatialMatchState,
    rng: random.Random,
    openness: float = 0.0,
    overlap: int = 0,
    favored_player: Optional[str] = None,
) -> Optional[dict]:
    """If the current carrier is pressured and chooses to pass, start it.

    Returns an event dict describing the pass if one started, else None.
    This only STARTS the pass - the ball goes into flight (see
    `SpatialMatchState.pass_*` fields) rather than teleporting instantly;
    `simulation.py`'s `step()` interpolates the ball's position each tick and
    calls `_resolve_pass` once the flight duration elapses.

    `openness`/`overlap` (Phase 6.9, see `spatial_awareness.py`): an open
    lane ahead suppresses the pass chance (prefer continuing to run), and a
    genuine overlap biases target selection toward the advantaged side.
    """
    carrier = state.ball.carrier
    if carrier is None:
        return None

    nearest = nearest_defender_distance(state, carrier)
    if nearest is None or nearest > PASS_PRESSURE_RANGE_M:
        state.pass_decision_at = None  # out of pressure - next episode starts with a fresh decision
        return None

    # Phase 8 deep calibration R3: only ask "pass or not" once per
    # PASS_DECISION_INTERVAL_S while continuously pressured, not every tick.
    if state.pass_decision_at is not None and (state.clock_seconds - state.pass_decision_at) < PASS_DECISION_INTERVAL_S:
        return None
    state.pass_decision_at = state.clock_seconds

    effective_chance = PASS_CHANCE_PER_TICK * max(OPEN_LANE_PASS_SUPPRESSION_FLOOR, (1.0 - openness) ** 2)
    if rng.random() > effective_chance:
        return None

    target = select_pass_target(state, carrier, overlap=overlap, favored_player=favored_player)
    if target is None:
        return None

    start_point = (carrier.x, carrier.y)
    end_point = (target.x, target.y)
    distance = _distance(carrier, target)
    duration = max(PASS_MIN_DURATION_S, min(PASS_MAX_DURATION_S, distance / PASS_SPEED_MPS))

    state.pass_started_at = state.clock_seconds
    state.pass_start_point = start_point
    state.pass_end_point = end_point
    state.pass_duration_s = duration
    state.pass_receiver = target
    state.pass_passer_side = carrier.team_side
    state.last_passer_name = carrier.player.name
    state.last_pass_time = state.clock_seconds

    state.ball.carrier = None  # loose/in-flight - no one "has" it mid-pass
    state.ball.x, state.ball.y = start_point
    from .ball import BallFlightState

    state.ball.flight_state = BallFlightState.IN_FLIGHT

    carrier.state = PlayerState.SUPPORTING
    carrier.carry_anchor_y = None

    return {
        "type": "pass",
        "t": state.clock_seconds,
        "from": carrier.player.name,
        "to": target.player.name,
        "team": carrier.team_side,
        "from_x": start_point[0],
        "to_x": end_point[0],
        "from_y": start_point[1],
        "to_y": end_point[1],
        "duration_s": duration,
    }
