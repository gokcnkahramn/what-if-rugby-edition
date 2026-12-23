"""Finite-state-machine states for individual player agents - Phase 2.

Deliberately small: Phase 2 is about WHICH state/action an agent picks and
WHERE it decides to move, not the mechanical resolution of passes, tackles,
rucks, scrums or kicks (Phases 3-5). States that imply a later-phase
mechanic (e.g. TACKLING, PASSING) are "intent" states only - the simulation
does not yet resolve what happens when two agents collide while one is in
TACKLING state; that resolution is explicitly out of scope here.
"""

from __future__ import annotations

from enum import Enum


class PlayerState(str, Enum):
    HOLDING_POSITION = "holding_position"

    # Attacking intents
    CARRYING = "carrying"
    SUPPORTING = "supporting"
    RUNNING_LINE = "running_line"
    CHASING_KICK = "chasing_kick"

    # Defending intents
    PRESSING = "pressing"
    DRIFTING = "drifting"
    MARKING = "marking"
    TACKLING = "tackling"  # intent only - no tackle resolution in Phase 2

    # Phase 4: a small number of nearest teammates-of-carrier/teammates-of-
    # tackler actually run to and cluster at the ruck point while it's being
    # contested, instead of the whole 30-agent field going motionless.
    RUCK_JOINING = "ruck_joining"

    IDLE = "idle"
