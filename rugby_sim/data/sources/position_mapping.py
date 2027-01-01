"""Turns the position labels of the sources into the positions of a player.

Many labels name a pair or a group: "prop", "lock", "back_row". Other matches
of the same player often tell which one is meant (`positions_played`); if none
does, he is at home in all of them. A player is one `Player` with several
positions (`Player.also_plays`), never several `Player`s.
"""

from __future__ import annotations

from collections import Counter
from typing import Dict, Iterable, Optional, Tuple

from ...models.position import FORWARDS, Position

Positions = Tuple[Position, ...]  # the usual one first

PROPS = (Position.LOOSEHEAD_PROP, Position.TIGHTHEAD_PROP)
LOCKS = (Position.LOCK_1, Position.LOCK_2)
FLANKERS = (Position.BLINDSIDE_FLANKER, Position.OPENSIDE_FLANKER)
BACK_ROW = FLANKERS + (Position.NUMBER_8,)
CENTRES = (Position.INSIDE_CENTRE, Position.OUTSIDE_CENTRE)
WINGS = (Position.LEFT_WING, Position.RIGHT_WING)

# The dataset's labels. "back_sub", "forward_sub" and the like say nothing.
_LABELS: Dict[str, Positions] = {
    "loosehead_prop": (Position.LOOSEHEAD_PROP,), "tighthead_prop": (Position.TIGHTHEAD_PROP,), "prop": PROPS,
    "hooker": (Position.HOOKER,), "lock": LOCKS, "second_row": LOCKS,
    "blindside_flanker": (Position.BLINDSIDE_FLANKER,), "openside_flanker": (Position.OPENSIDE_FLANKER,),
    "flanker": FLANKERS, "number_eight": (Position.NUMBER_8,), "number_8": (Position.NUMBER_8,), "back_row": BACK_ROW,
    "scrum_half": (Position.SCRUM_HALF,), "scrumhalf": (Position.SCRUM_HALF,),
    "fly_half": (Position.FLY_HALF,), "flyhalf": (Position.FLY_HALF,), "outside_half": (Position.FLY_HALF,),
    "left_wing": (Position.LEFT_WING,), "right_wing": (Position.RIGHT_WING,), "wing": WINGS, "winger": WINGS,
    "inside_centre": (Position.INSIDE_CENTRE,), "outside_centre": (Position.OUTSIDE_CENTRE,),
    "centre": CENTRES, "center": CENTRES, "fullback": (Position.FULLBACK,), "full_back": (Position.FULLBACK,),
}

# For sources that only know one position of a pair.
_NOT_TOLD_APART = {pair[0]: pair for pair in (PROPS, LOCKS, FLANKERS, CENTRES, WINGS)}

# Somebody is at home where he plays at least this share of the matches he
# plays in his usual position.
_AT_HOME = 0.2


def positions_of_label(label: Optional[str]) -> Positions:
    return _LABELS.get(str(label or "").strip().lower(), ())


def positions_played(labels: Iterable[str]) -> Positions:
    """The positions these match labels speak of, the usual one first.

    Some labels are plainly wrong: one provider has a scrum-half as a number
    eight for a whole season. So only the half of the team counts that most of
    his matches fit, not counting the vague "back_row"."""
    matches = Counter(positions for positions in map(positions_of_label, labels) if positions)
    halves = Counter()
    for positions, n in matches.items():
        if positions != BACK_ROW:
            halves[positions[0] in FORWARDS] += n
    if halves:
        is_forward = halves.most_common(1)[0][0]
        matches = {positions: n for positions, n in matches.items() if (positions[0] in FORWARDS) == is_forward}
    clear = Counter({positions[0]: n for positions, n in matches.items() if len(positions) == 1})
    played = Counter(clear)
    for positions, n in matches.items():
        if len(positions) > 1:  # shared out the way his clear matches are
            known = sum(clear[p] for p in positions)
            for p in positions:
                played[p] += n * (clear[p] / known if known else 1 / len(positions))
    if not played:
        return ()
    order = list(Position)
    ranked = sorted(played, key=lambda p: (-played[p], order.index(p)))
    return tuple(p for p in ranked if played[p] >= _AT_HOME * played[ranked[0]])


def with_unknown_twin(position: Position) -> Positions:
    """For a squad list with one name for both props, both wings and so on."""
    return _NOT_TOLD_APART.get(position, (position,))
