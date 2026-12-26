"""Injuries - reuses `match_engine.py`'s own taxonomy (severity tiers,
injury types, the concussion return-to-play rule) directly rather than
reinventing it, since the real-world injury profile doesn't change with the
engine simulating the contact.

This engine has no "drive" concept, so there's no single `P_INJURY_PER_DRIVE`
analogue to port verbatim. Instead the roll is gated at this engine's own
recurring contact-resolution events - ruck resolution (already documented
elsewhere in `simulation.py` as "this engine's closest recurring analogue to
a drive boundary", the same event the periodic card roll piggybacks on),
scrum resolution, and maul drive ticks - each a genuine, bounded-cadence
contact event, not a per-animation-frame roll. Open-field tackles get their
own, slightly higher chance, since that's where most real contact (and real
injuries) actually happens.

Calibrated via `scripts/calibrate_spatial_injuries.py` against the old
engine's own baseline rate (`P_INJURY_PER_DRIVE=0.012` x ~32 drives/match x
2 teams =~ 0.77+/match before its own fatigue multiplier) - see that script
for the measured numbers behind these constants.
"""

from __future__ import annotations

import random
from typing import List, Optional, Sequence, Tuple

from rugby_sim.engine.match_engine import INJURY_SEVERITY_TIERS, INJURY_TYPES

from .player_agent import PlayerAgent

# First pass (0.0035/0.01/0.015/0.01) measured at 6.62 injuries/match over 8
# full matches via `scripts/calibrate_spatial_injuries.py` - ~6.6x the old
# engine's own ~0.7-1.3/match baseline. A second pass scaled down by that
# factor (0.0005/0.0015/0.0022/0.0015) measured at 0.50/match - a bit below
# the band and noisy at this sample size (0 or 2 per match). Scaled back up
# ~1.8x here to land closer to the middle of the band.
TACKLE_INJURY_CHANCE = 0.0009
RUCK_INJURY_CHANCE = 0.0027
SCRUM_INJURY_CHANCE = 0.004
MAUL_DRIVE_INJURY_CHANCE = 0.0027


def roll_injury_details(rng: random.Random) -> Tuple[str, str, int]:
    """Rolls (severity_name, injury_type, layoff_matches) - identical logic
    to `match_engine.py`'s `_apply_injury`, including the concussion
    re-roll (a concussion never resolves to a same-match zero-layoff "knock",
    real graduated return-to-play protocol)."""
    severity, _weight, layoff_matches = rng.choices(
        INJURY_SEVERITY_TIERS, weights=[t[1] for t in INJURY_SEVERITY_TIERS],
    )[0]
    injury_type = rng.choices(INJURY_TYPES, weights=[t[1] for t in INJURY_TYPES])[0][0]
    if injury_type == "concussion" and layoff_matches == 0:
        non_zero_tiers = [t for t in INJURY_SEVERITY_TIERS if t[2] > 0]
        severity, _weight, layoff_matches = rng.choices(
            non_zero_tiers, weights=[t[1] for t in non_zero_tiers],
        )[0]
    return severity, injury_type, layoff_matches


def pick_fatigue_weighted_victim(rng: random.Random, candidates: Sequence[PlayerAgent]) -> Optional[PlayerAgent]:
    """Same weighting as `match_engine.py`'s `_apply_injury`: a more tired
    player is more likely to be the one who gets hurt, floored at 1.0 so even
    a fully fresh player keeps some (much smaller) chance."""
    pool: List[PlayerAgent] = list(candidates)
    if not pool:
        return None
    weights = [max(1.0, 100.0 - a.stamina) for a in pool]
    return rng.choices(pool, weights=weights, k=1)[0]


def maybe_roll_injury(rng: random.Random, chance: float) -> bool:
    return rng.random() < chance
