"""Contested ruck resolution - Phase 4.

Phase 3 left rucks as a placeholder: a fixed timer that always gave the ball
straight back to the tackled team, just so play didn't freeze forever. This
module replaces that with a real two-sided contest using actual `Player`
attributes, via the simulation's own seeded RNG (`self.rng`) so outcomes stay
deterministic for a given seed.

Scope: a single probabilistic retain/turnover roll per ruck, driven by the
attacking team's nearest support player (protecting/clearing the ball) vs the
defending team's nearest contesting player (jackaling for it). A rare
"infringement" roll is folded into the turnover outcome with a one-line stub
comment - full penalty/offside law compliance is Phase 6's job, not this
module's.
"""

from __future__ import annotations

import math
import random
from typing import Optional

from .player_agent import PlayerAgent, form_adjusted

RUCK_TURNOVER_LOGISTIC_SCALE = 12.0
# Real rucks are won by the attacking team the large majority of the time
# (support typically arrives first and is already facing the right way) -
# this constant biases the contest toward retention even when both sides'
# contest attributes are roughly equal.
RUCK_ATTACKER_ADVANTAGE = 15.0
RUCK_TURNOVER_CHANCE_MIN = 0.05
RUCK_TURNOVER_CHANCE_MAX = 0.45

# Rare off-feet/not-releasing infringement at the ruck - Phase 6 will give
# this a real penalty/restart outcome; for now it just folds into "turnover"
# (possession changes either way, which is the only consequence Phase 4 models).
RUCK_INFRINGEMENT_CHANCE = 0.04

# Added in the recent rules-compliance pass: a second, DISTINCT ruck infringement - the contesting
# defender ("jackal") going off their feet / putting hands in the ruck,
# rather than the attacking side's existing off-feet/not-releasing roll
# above. Deliberately kept at a low, conservative base rate (roughly a third
# of the scrum foul's base rate) so this is an occasional additional foul
# source, not a material change to ruck outcome rates - mirrors
# `scrum.resolve_scrum_foul`'s discipline-driven shape but for a single
# defender (the jackal already singled out by `resolve_ruck_contest`) rather
# than a whole pack average.
RUCK_DEFENDER_FOUL_BASE_CHANCE = 0.008
RUCK_DEFENDER_FOUL_DISCIPLINE_SCALE = 0.0004  # per point discipline is below 70


def resolve_ruck_defender_foul(jackal: Optional[PlayerAgent], rng: random.Random) -> bool:
    """Rolled once per ruck (only when the attacking side's own infringement
    roll above did NOT already fire, so at most one foul is ever attributed
    to a single ruck) - does the single defender contesting the ball (the
    "jackal") go off their feet / put hands in where they shouldn't. No
    defender present (e.g. no one near enough to contest) means no foul is
    possible."""
    if jackal is None:
        return False
    discipline = jackal.player.attributes.discipline
    chance = RUCK_DEFENDER_FOUL_BASE_CHANCE + max(0.0, 70.0 - discipline) * RUCK_DEFENDER_FOUL_DISCIPLINE_SCALE
    return rng.random() < chance


def _support_power(agent: PlayerAgent) -> float:
    """How well this attacker protects/clears out the ball at the ruck."""
    a = agent.player.attributes
    return form_adjusted(agent, a.strength * 0.4 + a.fitness * 0.3 + a.positioning * 0.3)


def _jackal_power(agent: PlayerAgent) -> float:
    """How well this defender contests/steals the ball at the ruck."""
    a = agent.player.attributes
    return form_adjusted(agent, a.strength * 0.35 + a.tackling * 0.35 + a.game_intelligence * 0.3)


def _nearest(agent: PlayerAgent, candidates: list[PlayerAgent]) -> Optional[PlayerAgent]:
    if not candidates:
        return None
    return min(candidates, key=lambda c: math.hypot(c.x - agent.x, c.y - agent.y))


def select_exit_receiver(
    ruck_point: tuple,
    attack_direction: int,
    candidates: list[PlayerAgent],
) -> Optional[PlayerAgent]:
    """Phase 4.5: pick the nearest teammate positioned BEHIND the ruck point
    along the (new) attacking direction - the functional scrum-half who
    receives the ball first off the back of a ruck. Real rugby does not pop
    the ball straight back to whoever's nearest overall (which was often a
    forward still at/ahead of the breakdown) - it goes to whoever is onside
    and already set up behind the contact to distribute from. Falls back to
    nearest-overall only if nobody qualifies as "behind" (e.g. a team pinned
    right on its own line with no one deeper).
    """
    behind = [a for a in candidates if (ruck_point[0] - a.x) * attack_direction > 0]
    pool = behind if behind else candidates
    if not pool:
        return None
    return min(pool, key=lambda a: math.hypot(a.x - ruck_point[0], a.y - ruck_point[1]))


def resolve_ruck_contest(
    tackled_carrier: PlayerAgent,
    attacking_team_agents: list[PlayerAgent],
    defending_team_agents: list[PlayerAgent],
    rng: random.Random,
) -> dict:
    """Resolve one ruck contest. Returns a dict describing the outcome:

    {"outcome": "retained" | "turnover", "support": PlayerAgent | None,
     "jackal": PlayerAgent | None, "turnover_chance": float, "infringement": bool}
    """
    supporters = [a for a in attacking_team_agents if a is not tackled_carrier]
    nearest_support = _nearest(tackled_carrier, supporters)
    nearest_jackal = _nearest(tackled_carrier, defending_team_agents)

    attack_power = _support_power(nearest_support) if nearest_support is not None else _support_power(tackled_carrier)
    defense_power = _jackal_power(nearest_jackal) if nearest_jackal is not None else 0.0

    diff = defense_power - attack_power - RUCK_ATTACKER_ADVANTAGE
    turnover_chance = 1.0 / (1.0 + math.exp(-diff / RUCK_TURNOVER_LOGISTIC_SCALE))
    turnover_chance = max(RUCK_TURNOVER_CHANCE_MIN, min(RUCK_TURNOVER_CHANCE_MAX, turnover_chance))

    roll = rng.random()
    infringement = roll < RUCK_INFRINGEMENT_CHANCE
    if infringement:
        outcome = "turnover"
        defender_foul = False
    else:
        outcome = "turnover" if roll < turnover_chance else "retained"
        # Only rolled when the attacking side didn't already infringe above -
        # keeps the two foul types mutually exclusive per ruck, same as a
        # real ruck only ever producing one penalty.
        defender_foul = resolve_ruck_defender_foul(nearest_jackal, rng)

    return {
        "outcome": outcome,
        "support": nearest_support,
        "jackal": nearest_jackal,
        "turnover_chance": turnover_chance,
        "infringement": infringement,
        "defender_foul": defender_foul,
    }
