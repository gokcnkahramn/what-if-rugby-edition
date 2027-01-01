"""The parts of the pitch that the commentary and the statistics of both engines speak
of."""

from __future__ import annotations

from enum import Enum


class Zone(Enum):
    """Where the ball is, by the team whose line is near. Which end of the
    pitch that is doesn't matter, so nothing changes at half-time."""
    HOME_TRYLINE = "home_tryline"
    HOME_22 = "home_22"
    MIDFIELD = "midfield"
    AWAY_22 = "away_22"
    AWAY_TRYLINE = "away_tryline"


class Side(Enum):
    """The side of the pitch, for somebody in the stand: which wing is near."""
    LEFT = "left"
    MIDDLE = "middle"
    RIGHT = "right"


ZONES, SIDES = tuple(Zone), tuple(Side)
# The same places as the attack sees them, from its own line on.
SEEN_BY_THE_ATTACK = ("own_tryline", "own_22", "midfield", "attacking_22", "attacking_tryline")
