"""Injuries, the same for both engines: who gets hurt, how badly, and what kind of
injury it is. The numbers are estimates, no medical model."""

from __future__ import annotations

import random
from typing import NamedTuple, Sequence, Tuple

# (name, how often, matches missed afterwards). A knock can still end this match.
INJURY_SEVERITY_TIERS: Tuple[Tuple[str, float, int], ...] = (
    ("knock", 0.45, 0),
    ("muscle strain", 0.30, 1),
    ("significant injury", 0.18, 2),
    ("serious injury", 0.07, 3),
)

# (name, how often). Has nothing to do with how bad it is, except for a
# concussion: after one of those nobody plays the next match.
INJURY_TYPES: Tuple[Tuple[str, float], ...] = (
    ("hamstring strain", 0.20),
    ("ankle sprain", 0.18),
    ("shoulder injury", 0.15),
    ("knee injury", 0.12),
    ("calf strain", 0.12),
    ("rib injury", 0.10),
    ("concussion", 0.08),
    ("groin strain", 0.05),
)


class Injury(NamedTuple):
    severity: str
    type: str
    layoff_matches: int


def who_gets_hurt(conditions: Sequence[float], rng: random.Random) -> int:
    """The number of the unlucky one among those who might be. The more tired
    somebody is, the more likely it is him."""
    return rng.choices(range(len(conditions)), weights=[max(1.0, 100.0 - c) for c in conditions], k=1)[0]


def roll_injury(rng: random.Random) -> Injury:
    severity, _, layoff = _one_of(INJURY_SEVERITY_TIERS, rng)
    kind = _one_of(INJURY_TYPES, rng)[0]
    if kind == "concussion" and layoff == 0:
        severity, _, layoff = _one_of([tier for tier in INJURY_SEVERITY_TIERS if tier[2]], rng)
    return Injury(severity, kind, layoff)


def _one_of(table: Sequence[tuple], rng: random.Random) -> tuple:
    return rng.choices(table, weights=[row[1] for row in table])[0]
