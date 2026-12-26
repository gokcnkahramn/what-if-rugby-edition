"""Maul resolution - Phase 5.

Trigger: `tackling.resolve_tackle` returning "maul_formed" (a carrier who
stayed on their feet under tackle pressure, with support able to bind on).
This is a deliberately simple placeholder-depth mechanic, not real
multi-agent maul physics: each short interval, a single weighted "drive"
contest (attacking pack strength vs defending pack strength, real
`Attributes.strength`/`fitness`) decides a small net gain, a stalemate, or
(after being held too long) a turnover - mirroring the same short-contest
pattern already used for rucks/scrums/lineouts.
"""

from __future__ import annotations

import random

from .player_agent import PlayerAgent, form_adjusted

MAUL_DRIVE_GAIN_M = 1.5  # metres gained on a successful drive tick
MAUL_MAX_TICKS_HELD = 3  # after this many unresolved drive ticks, forces a turnover (held up)


def _drive_power(agents: list[PlayerAgent]) -> float:
    if not agents:
        return 50.0
    return sum(
        form_adjusted(a, a.player.attributes.strength * 0.6 + a.player.attributes.fitness * 0.4)
        for a in agents
    ) / len(agents)


def resolve_maul_drive_tick(
    attacking_forwards: list[PlayerAgent],
    defending_forwards: list[PlayerAgent],
    rng: random.Random,
) -> dict:
    """One short maul-drive contest. Returns
    {"outcome": "gained" | "held" | "turnover", "gain_m": float}.
    """
    attack_power = _drive_power(attacking_forwards)
    defense_power = _drive_power(defending_forwards)
    advantage = (attack_power - defense_power) / 100.0  # roughly -1..1

    # Symmetric: a dominant defensive pack must be able to push back a weak
    # attacking pack's maul (raise turnover odds, cut gain odds), not just
    # cap the attacker's own bonus at zero. At advantage==0 (evenly matched
    # packs) this reduces to the original 8%/35% baseline unchanged, so a
    # balanced matchup's already-calibrated (Phase 8) behaviour is preserved.
    turnover_chance = max(0.03, min(0.35, 0.08 - advantage * 0.15))
    gained_chance = max(0.05, min(0.65, 0.35 + advantage * 0.3))

    roll = rng.random()
    if roll < turnover_chance:
        return {"outcome": "turnover", "gain_m": 0.0}
    if roll < turnover_chance + gained_chance:
        return {"outcome": "gained", "gain_m": MAUL_DRIVE_GAIN_M}
    return {"outcome": "held", "gain_m": 0.0}
