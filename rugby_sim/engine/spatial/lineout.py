"""Lineout resolution - Phase 5.

Trigger: a carrier/ball goes out of bounds (y <= FIELD_Y_MIN or y >=
FIELD_Y_MAX). Previously `simulation.py` silently clamped position at the
touchline forever with no consequence - this module gives that event a real
phase-of-play + outcome instead.

Scope: a single weighted throw-in contest using each side's best available
jumper (real `Attributes.lineout_jumping`/`lineout_throwing`), resolved via
the simulation's own seeded RNG. The throwing side has a real but modest
advantage (their jumper calls/times the jump). Ball exits via the same
scrum-half-style pattern as rucks/scrums.
"""

from __future__ import annotations

import math
import random
from typing import Optional

from .player_agent import PlayerAgent, form_adjusted

LINEOUT_THROWER_ADVANTAGE = 10.0
LINEOUT_LOSS_LOGISTIC_SCALE = 14.0
LINEOUT_LOSS_CHANCE_MIN = 0.1
LINEOUT_LOSS_CHANCE_MAX = 0.45

# Throw-straightness penalty, added in the recent rules-compliance pass.
# A crooked throw is always the THROWING side's own infringement
# under real law (Law 18), never the receiving side's - unlike the scrum
# foul roll in `scrum.py` this is not a two-sided contest, just one roll
# against the thrower's own skill/discipline. Same discipline+technique-driven
# logistic shape as `scrum.resolve_scrum_foul`/`tackling.is_dangerous_tackle`,
# not a flat constant.
LINEOUT_FOUL_BASE_CHANCE = 0.02
LINEOUT_FOUL_DISCIPLINE_SCALE = 0.0006
LINEOUT_FOUL_THROWING_SCALE = 0.0009


def _best_jumper_power(agents: list[PlayerAgent], throwing: bool) -> float:
    if not agents:
        return 50.0
    if throwing:
        thrower_skill = max(form_adjusted(a, a.player.attributes.lineout_throwing) for a in agents)
        jumper_skill = max(form_adjusted(a, a.player.attributes.lineout_jumping) for a in agents)
        return thrower_skill * 0.4 + jumper_skill * 0.6
    return max(form_adjusted(a, a.player.attributes.lineout_jumping) for a in agents)


def resolve_lineout_foul(
    throwing_side_agents: list[PlayerAgent],
    rng: random.Random,
) -> bool:
    """Rolled once per lineout, before the throw contest. A not-straight
    throw is always the throwing side's own fault - weaker lineout-throwing
    technique and lower discipline both raise the chance. Returns True if
    this lineout is blown up for a crooked throw (possession to the other
    side via a resulting penalty/free-kick, same machinery as a scrum foul)."""
    if not throwing_side_agents:
        return False
    thrower_skill = max(a.player.attributes.lineout_throwing for a in throwing_side_agents)
    discipline = sum(a.player.attributes.discipline for a in throwing_side_agents) / len(
        throwing_side_agents
    )
    chance = LINEOUT_FOUL_BASE_CHANCE
    chance += max(0.0, 70.0 - discipline) * LINEOUT_FOUL_DISCIPLINE_SCALE
    chance += max(0.0, 60.0 - thrower_skill) * LINEOUT_FOUL_THROWING_SCALE
    return rng.random() < chance


def resolve_lineout_contest(
    throwing_side_agents: list[PlayerAgent],
    other_side_agents: list[PlayerAgent],
    rng: random.Random,
) -> dict:
    """Resolve one lineout throw. Returns {"outcome": "won_throw" | "lost_throw", "loss_chance": float}."""
    throw_power = _best_jumper_power(throwing_side_agents, throwing=True)
    contest_power = _best_jumper_power(other_side_agents, throwing=False)

    diff = contest_power - throw_power - LINEOUT_THROWER_ADVANTAGE
    loss_chance = 1.0 / (1.0 + math.exp(-diff / LINEOUT_LOSS_LOGISTIC_SCALE))
    loss_chance = max(LINEOUT_LOSS_CHANCE_MIN, min(LINEOUT_LOSS_CHANCE_MAX, loss_chance))

    outcome = "lost_throw" if rng.random() < loss_chance else "won_throw"
    return {"outcome": outcome, "loss_chance": loss_chance}


def select_lineout_receiver(
    lineout_point: tuple,
    attack_direction: int,
    candidates: list[PlayerAgent],
) -> Optional[PlayerAgent]:
    behind = [a for a in candidates if (lineout_point[0] - a.x) * attack_direction > 0]
    pool = behind if behind else candidates
    if not pool:
        return None
    return min(pool, key=lambda a: math.hypot(a.x - lineout_point[0], a.y - lineout_point[1]))
