"""The referee. Nobody but a name: the decisions are in `penalties.py`."""

from __future__ import annotations

import random

_NAMES = ("J. Owens", "W. Barnes", "N. Berry", "A. Gardner", "M. Raynal")


def name_of_the_referee(rng: random.Random) -> str:
    return rng.choice(_NAMES)
