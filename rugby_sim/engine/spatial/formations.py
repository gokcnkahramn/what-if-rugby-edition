"""Standard kickoff formation layout - Phase 1 placeholder.

Mirrors the shape of the client-side `TEAM_SHEET_FORMATION` (a 0-150 x /
0-100 y box used for the team-management pitch view), translated into the
new 100m x 70m (+in-goal) spatial-engine coordinate system. This is a
starting-position layout only - real tactical formations/spacing are a
later-phase concern (Phase 2+).
"""

from __future__ import annotations

from typing import Dict, Tuple

from rugby_sim.models.position import Position

from .constants import HALFWAY_X, PITCH_WIDTH_M

# Offset back from the halfway line (metres) and y-position (0-70, metres)
# for each position, for the team attacking in the +x direction ("home").
# Roughly mirrors a real kickoff-receipt defensive alignment: forwards
# packed centrally, backs spread across the width.
_BASE_LAYOUT: Dict[Position, Tuple[float, float]] = {
    Position.LOOSEHEAD_PROP: (8.0, 25.0),
    Position.HOOKER: (8.0, 35.0),
    Position.TIGHTHEAD_PROP: (8.0, 45.0),
    Position.LOCK_1: (12.0, 30.0),
    Position.LOCK_2: (12.0, 40.0),
    Position.BLINDSIDE_FLANKER: (10.0, 20.0),
    Position.OPENSIDE_FLANKER: (10.0, 50.0),
    Position.NUMBER_8: (14.0, 35.0),
    Position.SCRUM_HALF: (18.0, 35.0),
    Position.FLY_HALF: (25.0, 35.0),
    Position.LEFT_WING: (22.0, 5.0),
    Position.INSIDE_CENTRE: (22.0, 27.0),
    Position.OUTSIDE_CENTRE: (22.0, 43.0),
    Position.RIGHT_WING: (22.0, 65.0),
    Position.FULLBACK: (35.0, 35.0),
}


def starting_positions(team_side: str) -> Dict[Position, Tuple[float, float]]:
    """x/y (metres) for each of the 15 positions, for the given side.

    "home" attacks in +x (faces away team's try line); "away" is the exact
    mirror image, attacking in -x, so the two packs line up facing each
    other across the halfway line, same as a real kickoff-receipt shape.
    """
    layout: Dict[Position, Tuple[float, float]] = {}
    for position, (depth, y) in _BASE_LAYOUT.items():
        if team_side == "home":
            x = HALFWAY_X - depth
        else:
            x = HALFWAY_X + depth
        layout[position] = (x, y)
    return layout
