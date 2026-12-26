"""Scoring - Phase 6.75.

Adds try detection, conversions, penalty kicks (via a minimal approximate
offside check), and drop goals, so a spatial match can actually produce a
score and keep playing afterward via a kickoff-equivalent restart. This is
NOT full law compliance - the offside check is a simple approximation meant
only to generate believable penalty opportunities, not to enforce every
nuance of the real offside law.
"""

from __future__ import annotations

import math
import random
from typing import Optional

from .constants import AWAY_TRY_LINE_X, HOME_TRY_LINE_X
from .player_agent import PlayerAgent, form_adjusted

TRY_POINTS = 5
CONVERSION_POINTS = 2
PENALTY_POINTS = 3
DROP_GOAL_POINTS = 3

# Conversion/penalty/drop-goal success chance mapping: a real `goal_kicking`
# attribute (0-100) scaled into a believable success-probability band, then
# nudged down by distance from the posts - simple and explainable rather
# than a physically modeled kick trajectory.
GOAL_KICK_BASE_CHANCE = 0.55
GOAL_KICK_ATTRIBUTE_WEIGHT = 0.35  # at attribute=100, adds +0.35 to base
GOAL_KICK_MIN_CHANCE = 0.1
GOAL_KICK_MAX_CHANCE = 0.95
GOAL_KICK_DISTANCE_PENALTY_PER_M = 0.006  # chance lost per metre from the posts

PENALTY_KICK_MAX_RANGE_M = 45.0  # beyond this, a team takes a tap-and-go instead
DROP_GOAL_RANGE_M = 35.0
DROP_GOAL_CENTRAL_CHANNEL_M = 20.0  # must be within this of the midline (y=35) to attempt
# Phase 8 calibration: a full 80-minute baseline run (seeds 1-5) showed
# 13-23 drop goals/match at the original 0.01/tick - real top-level rugby
# sees roughly 0-2 per match. Reduced ~30x; a carrier inside range for a
# sustained spell (the usual drop-goal situation) still gets a believable
# number of attempts over a full match, just not several per minute.
# Phase 8 deep calibration R2 (2026-12-19): after fixing the defensive-line
# sign bug (utility_ai.py's `_decide_defender`) that was letting most carries
# reach the try line untouched, a re-run at the above 0.0003 produced 1-9/
# match - acceptable at the low end but still occasionally high. Halved
# again given the now-much-lower overall possession-per-match count (fewer
# untouched runaway carries means fewer total "carrier deep in range" ticks
# to roll against, so this mild further cut keeps it in the 0-3 realistic
# band rather than compounding on top of the newly-realistic baseline).
DROP_GOAL_CHANCE_PER_TICK = 0.00012

OFFSIDE_TOLERANCE_M = 2.0  # how far ahead of the ball counts as genuinely offside
# Gates how often a genuinely-offside defender actually gets flagged - real
# referees don't call every marginal case instantly; this keeps penalties
# occasional rather than constant given the AI's positioning isn't law-perfect.
# Phase 8 calibration: the original 0.01/tick produced ~200-225 penalties in
# an 80-minute baseline run (seeds 1-5) - real matches award roughly 15-25.
# Reduced ~10x so the same genuinely-offside defender over a sustained
# open-play stretch still gets flagged eventually, just not within a second
# or two of first drifting marginally ahead of the ball.
# Phase 8 deep calibration R2 (2026-12-19): after the defensive-line sign fix
# (see DROP_GOAL_CHANCE_PER_TICK's note above), a re-run at the above 0.001
# still produced 42-73/match - real matches run ~15-25. Cut further;
# defenders now spend much more time in a genuine press/hold-line shape
# (rather than trailing the ball on the wrong side), so there are more
# ticks where a defender is marginally offside relative to the ball, which
# needed a bigger additional cut than the drop-goal constant above.
# Phase 8 deep calibration R3: the multi-presser defensive-engagement fix
# (utility_ai.py's `PRESSING_DEFENDER_COUNT=2`) puts more defenders into a
# genuine press/hold-line shape more of the time, producing more marginal-
# offside ticks than the single-presser model this constant was last tuned
# against - nudged down again to keep the combined penalty+accidental-offside-
# scrum count in a realistic band.
OFFSIDE_PENALTY_CHANCE_PER_TICK = 0.00025


def attack_direction(team_side: str) -> int:
    return 1 if team_side == "home" else -1


def best_kicker(agents: list[PlayerAgent]) -> Optional[PlayerAgent]:
    if not agents:
        return None
    return max(agents, key=lambda a: a.player.attributes.goal_kicking)


def goal_kick_success_chance(kicker: PlayerAgent, distance_m: float) -> float:
    goal_kicking = form_adjusted(kicker, kicker.player.attributes.goal_kicking)
    base = GOAL_KICK_BASE_CHANCE + (goal_kicking / 100.0) * GOAL_KICK_ATTRIBUTE_WEIGHT
    chance = base - max(0.0, distance_m - 10.0) * GOAL_KICK_DISTANCE_PENALTY_PER_M
    return max(GOAL_KICK_MIN_CHANCE, min(GOAL_KICK_MAX_CHANCE, chance))


def distance_to_posts(team_side: str, point: tuple) -> float:
    """Distance from `point` to the try line this team is attacking."""
    if team_side == "home":
        return max(0.0, AWAY_TRY_LINE_X - point[0])
    return max(0.0, point[0] - HOME_TRY_LINE_X)


def try_scored(carrier: PlayerAgent) -> bool:
    if carrier.team_side == "home":
        return carrier.x >= AWAY_TRY_LINE_X
    return carrier.x <= HOME_TRY_LINE_X


def find_offside_defender(
    ball_x: float,
    attacking_side: str,
    defending_agents: list[PlayerAgent],
    rng: random.Random,
) -> Optional[PlayerAgent]:
    """Simple, approximate offside check: a defender positioned further
    toward the attacking try line than the ball (beyond a small tolerance)
    during open play is a genuine law infringement in real rugby (offside at
    open play). This is NOT a full implementation of the offside law (no
    distinction for kicks/rucks/the 10m chase line etc. - those are a later,
    deeper law-compliance concern) - just enough to generate occasional,
    believable penalty opportunities. Gated by a low per-tick chance so it
    doesn't fire on every borderline tick.
    """
    direction = attack_direction(attacking_side)
    offenders = [a for a in defending_agents if direction * (a.x - ball_x) > OFFSIDE_TOLERANCE_M]
    if not offenders:
        return None
    if rng.random() > OFFSIDE_PENALTY_CHANCE_PER_TICK:
        return None
    return max(offenders, key=lambda a: direction * (a.x - ball_x))


def should_attempt_drop_goal(carrier: PlayerAgent, rng: random.Random) -> bool:
    if distance_to_posts(carrier.team_side, carrier.pos()) > DROP_GOAL_RANGE_M:
        return False
    if abs(carrier.y - 35.0) > DROP_GOAL_CENTRAL_CHANNEL_M:
        return False
    return rng.random() < DROP_GOAL_CHANCE_PER_TICK
