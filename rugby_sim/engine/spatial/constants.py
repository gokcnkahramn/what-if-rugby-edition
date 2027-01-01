"""The pitch and the clock of the Spatial Engine.

x runs from the dead-ball line behind the home side's goal to the one behind
the away side's, y from touchline to touchline, both in metres. The home side
attacks towards higher x all match long: that the teams change ends at half-time
only shows to those who watch (`Periods.shown_at`).
"""

from __future__ import annotations

PITCH_LENGTH_M = 100.0
PITCH_WIDTH_M = 70.0
IN_GOAL_DEPTH_M = 10.0  # the laws allow 6 to 22

FIELD_X_MIN, FIELD_X_MAX = 0.0, PITCH_LENGTH_M + 2 * IN_GOAL_DEPTH_M
FIELD_Y_MIN, FIELD_Y_MAX = 0.0, PITCH_WIDTH_M
HOME_TRY_LINE_X = IN_GOAL_DEPTH_M
AWAY_TRY_LINE_X = IN_GOAL_DEPTH_M + PITCH_LENGTH_M
HALFWAY_X = IN_GOAL_DEPTH_M + PITCH_LENGTH_M / 2
MIDDLE_Y = PITCH_WIDTH_M / 2

# One step of the simulation.
SIM_HZ = 10
SIM_DT = 1.0 / SIM_HZ
