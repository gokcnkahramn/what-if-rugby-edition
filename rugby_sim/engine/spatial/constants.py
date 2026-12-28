"""Shared constants for the Phase 1 spatial engine skeleton."""

from __future__ import annotations

# Pitch dimensions per SPATIOTEMPORAL.md PART 4 - normalized metres.
# Origin (0, 0) is the corner of the home in-goal area; x runs the length
# of the pitch (home try line at x=IN_GOAL_DEPTH, away try line at
# x=IN_GOAL_DEPTH + PITCH_LENGTH), y runs the width.
PITCH_LENGTH_M = 100.0
PITCH_WIDTH_M = 70.0
IN_GOAL_DEPTH_M = 10.0  # law allows 6-22m; 10m is a reasonable starting default

FIELD_X_MIN = 0.0
FIELD_X_MAX = PITCH_LENGTH_M + 2 * IN_GOAL_DEPTH_M
FIELD_Y_MIN = 0.0
FIELD_Y_MAX = PITCH_WIDTH_M

HOME_TRY_LINE_X = IN_GOAL_DEPTH_M
AWAY_TRY_LINE_X = IN_GOAL_DEPTH_M + PITCH_LENGTH_M
HALFWAY_X = IN_GOAL_DEPTH_M + PITCH_LENGTH_M / 2

# Fixed simulation timestep - 15 Hz to start, per the brief's "10-20 Hz" guidance.
SIM_HZ = 15
SIM_DT = 1.0 / SIM_HZ

# A full 80-real-minute match's simulated clock length - single source of
# truth (was previously only defined, redundantly, inside api_spatial_demo.py,
# which this engine itself had no way to know). `SpatialSimulation.step` needs
# it to know when half-time (`HALF_TIME_SECONDS`) is due for the end-swap
# (user-reported gap: teams never changed ends/had a half-time break at all).
FULL_MATCH_SECONDS = 4800.0
HALF_TIME_SECONDS = FULL_MATCH_SECONDS / 2.0

# Fallback top speed (m/s) for a player with no derivable pace attribute.
DEFAULT_MAX_SPEED_MS = 7.0
# Real elite sprint speed is roughly 8-9 m/s; attribute-scaled speed is
# clamped into this range so a 0-100 pace attribute maps onto something
# physically plausible rather than an arbitrary unit.
MIN_MAX_SPEED_MS = 5.5
MAX_MAX_SPEED_MS = 9.0
