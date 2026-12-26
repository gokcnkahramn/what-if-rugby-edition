"""Tackle resolution - Phase 3.

Phase 2 already gets a defender into `PlayerState.TACKLING` (intent only,
contact range) and a carrier into `PlayerState.CARRYING`; this module adds
the actual mechanical resolution of that contact, reusing the logistic
power-comparison pattern already validated in the throwaway vertical-slice
check (`rugby_sim/engine/spatial_prototype.py`), but driven by REAL `Player`
attributes instead of placeholder constants.

Scope (Phase 3): two outcomes (tackled-and-held, broken tackle). A successful
"tackled" outcome transitions `phase_of_play` to a RUCK placeholder/contest.

Phase 5 adds a third outcome, "maul_formed": a strong carrier (high strength)
tackled by a less dominant defender while still on their feet can instead
stay upright and drive forward with arriving support, forming a MAUL instead
of going to ground for a ruck. Kept deliberately simple - see `maul.py` for
the (equally simple) drive/stalemate resolution once a maul phase begins.
"""

from __future__ import annotations

import math
import random

from .player_agent import PlayerAgent, form_adjusted

TACKLE_BREAK_LOGISTIC_SCALE = 10.0  # same shape as the vertical-slice prototype

# Phase 8 calibration: a full 80-minute self-play baseline (ENGLAND_SAMPLE vs
# itself - i.e. genuinely evenly matched tackler/carrier attributes on
# average) produced 107-120 tries/match, ~3-5x real top-level rugby's typical
# 2-6 combined. Root cause traced to this formula having NO baseline bias
# toward the defender: with `diff` near 0 for evenly matched players, the
# logistic gives a ~50% break-tackle chance on PRACTICALLY EVERY contact -
# real rugby tackle completion rates run roughly 85-95% even between
# similarly-skilled players (a defender in a set, square-on TACKLING-range
# contact has a large inherent advantage a pure attribute differential alone
# doesn't capture - first-mover body position, the carrier already
# committed to a line, etc). This constant shifts `diff` toward the tackler
# by a fixed amount before the logistic, so two evenly-matched players now
# resolve to roughly a 10% break chance (one real game-adjacent coinflip
# category, not a 50/50) - genuine mismatches (e.g. a quick back vs a front
# -row forward) still swing meaningfully off this baseline in either
# direction, exactly as before, just centered realistically instead of at an
# even coinflip for equal attributes.
TACKLE_DEFENDER_BIAS = 22.0

# Phase 5: chance a tackle that would otherwise be "tackled" instead stays on
# its feet and forms a maul, scaled by how much the carrier's strength
# exceeds the tackler's (a dominant ball-carrier is more likely to stay
# upright than get driven to ground).
MAUL_FORM_BASE_CHANCE = 0.12
MAUL_FORM_STRENGTH_SCALE = 0.004  # per point of (carrier_strength - tackler_strength)

# Phase 6.95: a second, genuinely distinct foul type beyond scoring.py's
# existing offside check - a mistimed/dangerous (high) tackle. Low-discipline
# defenders are more likely to commit it; it's checked before the normal
# tackled/broken/maul resolution since foul play pre-empts a fair outcome.
DANGEROUS_TACKLE_BASE_CHANCE = 0.01
DANGEROUS_TACKLE_DISCIPLINE_SCALE = 0.0006  # per point discipline is below 70
# Added in the recent rules-compliance pass: a cheap tackle-height/technique proxy - this engine has
# no real contact-point geometry, so "where did the tackle land" is
# approximated by the tackler's own `tackle_technique` attribute (already
# used by `tackler_power` below) rather than adding any new state. A
# technically poor tackler is more likely to go in high/reckless on top of
# the existing discipline-driven chance, not instead of it - kept at roughly
# half the discipline term's weight so this doesn't dominate the roll.
DANGEROUS_TACKLE_TECHNIQUE_SCALE = 0.0003  # per point tackle_technique is below 60


def is_dangerous_tackle(defender: PlayerAgent, rng: random.Random) -> bool:
    attrs = defender.player.attributes
    chance = DANGEROUS_TACKLE_BASE_CHANCE
    chance += max(0.0, 70.0 - attrs.discipline) * DANGEROUS_TACKLE_DISCIPLINE_SCALE
    chance += max(0.0, 60.0 - attrs.tackle_technique) * DANGEROUS_TACKLE_TECHNIQUE_SCALE
    return rng.random() < chance


def tackler_power(defender: PlayerAgent) -> float:
    attrs = defender.player.attributes
    raw = attrs.tackling * 0.5 + attrs.tackle_technique * 0.3 + attrs.strength * 0.2
    return form_adjusted(defender, raw)


def carrier_evasion_power(carrier: PlayerAgent) -> float:
    attrs = carrier.player.attributes
    raw = attrs.footwork * 0.4 + attrs.agility * 0.3 + attrs.strength * 0.3
    return form_adjusted(carrier, raw)


def resolve_tackle(carrier: PlayerAgent, defender: PlayerAgent, rng: random.Random) -> str:
    """Single probabilistic tackle resolution. Returns "tackled", "broken_tackle",
    "maul_formed", or "foul_play" (a dangerous/high tackle - penalty + card roll)."""
    if is_dangerous_tackle(defender, rng):
        return "foul_play"

    diff = tackler_power(defender) - carrier_evasion_power(carrier) + TACKLE_DEFENDER_BIAS
    break_chance = 1.0 / (1.0 + math.exp(diff / TACKLE_BREAK_LOGISTIC_SCALE))
    if rng.random() < break_chance:
        return "broken_tackle"

    strength_edge = carrier.player.attributes.strength - defender.player.attributes.strength
    maul_chance = max(0.0, min(0.5, MAUL_FORM_BASE_CHANCE + strength_edge * MAUL_FORM_STRENGTH_SCALE))
    if rng.random() < maul_chance:
        return "maul_formed"
    return "tackled"
