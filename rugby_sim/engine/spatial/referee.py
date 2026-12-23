"""Referee entity - Phase 6.96.

This is consolidation/presence only: the foul/offside/scoring/card rules
already exist and already fire correctly from `clock_seconds=0` via
`scoring.py`, `cards.py`, and `tackling.py` (see those modules). Before this
phase, their outcomes were scattered across independent `self.events.append`
calls with no single entity representing "the referee" who made the call.

`Referee` is instantiated as part of `SpatialMatchState` construction (see
`SpatialSimulation._build_initial_state`), so it is literally present at
kickoff rather than being created lazily on the first foul. Its `log()`
method is a thin, side-effect-only recorder: it appends to the already
existing (previously unused) `SpatialMatchState.referee_decisions` list and
otherwise changes nothing about when/why/how often a decision happens.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import List

# No referee-name data pool exists anywhere in the repo (checked
# `rugby_sim/data/`), so this is a small, self-contained placeholder set -
# purely cosmetic, not tied to any real-world official.
_REFEREE_NAMES = [
    "J. Owens",
    "W. Barnes",
    "N. Berry",
    "A. Gardner",
    "M. Raynal",
]


@dataclass
class Referee:
    name: str
    decisions: List[dict] = field(default_factory=list)

    @classmethod
    def assign(cls, rng: random.Random) -> "Referee":
        return cls(name=rng.choice(_REFEREE_NAMES))

    def log(self, match_state, ruling: str, **data) -> dict:
        """Record a ruling. Mirrors the entry onto the already-existing
        `match_state.referee_decisions` list (previously declared but never
        populated by any code) so the referee's log and the match state's
        own record stay the same object - no parallel bookkeeping.
        """
        entry = {"t": match_state.clock_seconds, "ruling": ruling, **data}
        self.decisions.append(entry)
        match_state.referee_decisions.append(entry)
        return entry
