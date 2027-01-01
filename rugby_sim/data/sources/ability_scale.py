"""What the numbers from 1 to 100 mean: one scale for all positions.

A fly-half's 75 for the kicking game and a prop's 30 can be compared, the
fly-half kicks better. So every ability has a range for each position, from
the weakest to the best professionals who play there, and a player has a place
(`share`, 0 to 1) within the range of his own position.

The ranges are the 5th to 97th percentile of each position in the only source
that rates players of all positions on a single scale, the 1,904 players of
`rugby08_dataset.py`. It doesn't rate aerial, lineout throwing, offload and
footwork; those rows, and the lineout jumping of positions that never jump,
follow from what a position does in a match.
"""

from __future__ import annotations

import hashlib
from typing import Dict, Tuple

from ...models.attributes import Attributes
from ...models.position import Position

_RANGES = """
                    prop   hooker  lock    6      7      8      9     10    centre  wing   15
pace                39-66  41-71  45-72  50-72  50-81  54-77  59-82  61-80  66-87  70-93  67-89
acceleration        35-70  36-71  41-73  41-77  44-76  43-77  52-88  57-84  58-87  62-91  61-90
strength            61-93  58-89  62-91  56-89  61-86  64-90  40-81  34-77  48-87  40-85  40-80
fitness             55-90  56-92  58-92  60-92  64-93  59-92  64-92  60-93  59-92  64-91  64-93
agility             30-65  36-72  32-69  41-70  36-72  36-72  41-89  48-86  54-85  52-90  55-91
tackling            50-85  56-85  52-86  56-91  60-87  56-86  41-82  36-78  50-86  43-83  46-85
tackle_technique    49-84  51-84  48-84  50-89  52-86  52-85  47-80  45-79  50-85  40-80  49-85
aerial              20-50  25-55  50-85  42-78  40-74  45-80  35-66  42-76  46-80  52-88  60-93
scrummaging         57-92  55-87  53-85  41-82  40-83  45-85   2-20   2-20   2-25   2-20   2-20
lineout_jumping     10-35  10-35  55-92  35-85  20-76  30-82   5-25   5-25   5-25   5-25   5-25
lineout_throwing     5-30  58-88   5-30   5-30   5-30   5-30   5-25   5-25   5-25   5-25   5-25
handling            44-76  46-79  43-78  40-80  41-85  44-83  48-93  52-92  50-92  41-83  49-88
passing             35-72  35-77  36-76  36-74  35-76  40-78  55-89  54-89  46-87  34-79  42-82
offload             25-62  30-68  30-72  34-76  34-78  42-84  36-74  40-80  48-90  42-84  42-84
footwork            20-55  28-64  22-58  32-70  36-74  40-78  48-86  48-88  52-90  56-95  54-93
kicking_game         8-42   8-48   8-50  12-50  14-55  15-55  52-86  62-91  39-82  33-81  48-85
goal_kicking         2-20   2-20   2-20   2-20   2-20   2-20  11-70  33-92  13-70   7-70  14-85
place_kicking_range  2-20   2-20   2-20   2-20   2-20   2-20  11-65  33-87  13-65   7-65  14-80
game_intelligence   25-70  32-78  30-77  34-80  36-82  38-85  48-88  52-90  45-86  42-84  46-88
positioning         44-88  43-88  41-90  42-87  47-91  41-89  38-88  42-91  46-89  41-87  45-89
leadership          30-70  30-70  30-70  30-70  30-70  30-70  30-70  30-70  30-70  30-70  30-70
discipline          32-85  35-87  28-84  29-87  41-87  43-87  42-89  52-90  52-90  50-89  51-91
composure           38-87  37-87  37-88  42-88  48-88  43-90  41-88  44-91  40-88  40-87  42-89
versatility         20-60  20-60  20-60  20-60  20-60  20-60  20-60  20-60  20-60  20-60  20-60
"""
_COLUMN = {
    Position.LOOSEHEAD_PROP: 0, Position.TIGHTHEAD_PROP: 0, Position.HOOKER: 1, Position.LOCK_1: 2, Position.LOCK_2: 2,
    Position.BLINDSIDE_FLANKER: 3, Position.OPENSIDE_FLANKER: 4, Position.NUMBER_8: 5, Position.SCRUM_HALF: 6,
    Position.FLY_HALF: 7, Position.INSIDE_CENTRE: 8, Position.OUTSIDE_CENTRE: 8, Position.LEFT_WING: 9,
    Position.RIGHT_WING: 9, Position.FULLBACK: 10,
}
_ROWS: Dict[str, Tuple[Tuple[int, ...], ...]] = {
    row.split()[0]: tuple(tuple(map(int, cell.split("-"))) for cell in row.split()[1:])
    for row in _RANGES.strip().splitlines()[1:]
}

# Where somebody stands who hasn't shown anything yet: a coach has others he
# would rather pick, so it is a little below the middle.
UNPROVEN = 0.35
_LUCK = 0.12  # two unknown players of one position still aren't the same


def rating(ability: str, position: Position, share: float) -> float:
    """`share` 0 is the weakest professional at `position`, 1 the best."""
    low, high = _ROWS[ability][_COLUMN[position]]
    return low + (high - low) * share


def attributes_at(position: Position, share: float = UNPROVEN, name: str = "") -> Attributes:
    """For somebody of whom only the position is known, or little more. With a
    `name` each ability is a bit better or worse, always the same for that
    name."""
    def luck(ability: str) -> float:
        if not name:
            return 0.0
        number = int(hashlib.sha256(f"{name}:{ability}".encode("utf-8")).hexdigest()[:8], 16)
        return _LUCK * (2 * number / 0xFFFFFFFF - 1)

    return Attributes(**{
        ability: round(rating(ability, position, min(1.0, max(0.0, share + luck(ability))))) for ability in _ROWS
    }).clamp()
