"""The ball - Phase 1 skeleton only (stationary at kickoff spot, no physics yet)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional

from .player_agent import PlayerAgent


class BallFlightState(str, Enum):
    GROUNDED = "grounded"
    HELD = "held"
    IN_FLIGHT = "in_flight"


@dataclass
class Ball:
    x: float = 0.0
    y: float = 0.0
    vx: float = 0.0
    vy: float = 0.0

    owner_team: Optional[str] = None  # "home" | "away" | None
    carrier: Optional[PlayerAgent] = None

    flight_state: BallFlightState = BallFlightState.GROUNDED
    phase_of_play: str = "pre_kickoff"
