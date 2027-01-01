"""Where the side with the ball stands: three drawings for a ruck, a scrum and a lineout,
one through the forwards, one that is balanced and one out to the backs. `shapes.py` turns
them into points on the pitch.

A place is metres across the pitch from the ball and metres back from it. "Across" counts
towards the side where the attack wants to go. At a lineout it is metres from the touchline.
"""

from __future__ import annotations

from typing import Dict, NamedTuple, Sequence, Tuple

from ...models.position import Position

Place = Tuple[float, float]  # (across, back)
Backs = Dict[Position, Place]

SH, FH, IC, OC, FB = (
    Position.SCRUM_HALF, Position.FLY_HALF, Position.INSIDE_CENTRE, Position.OUTSIDE_CENTRE, Position.FULLBACK)


class Formation(NamedTuple):
    backs: Backs
    wings: Tuple[Place, Place]  # on the open side and on the other
    forwards: Sequence[Place] = ()  # the first place goes to whoever is nearest to it, and so on

    @property
    def width(self) -> float:
        """The room it takes. With less they stand closer together."""
        return self.wings[0][0] + 1.0

    def deeper(self, times: float) -> "Formation":
        """With the backs further behind the ball, or closer to it."""
        def back(place: Place) -> Place:
            return place[0], place[1] * times
        return self._replace(backs={position: place if position is SH else back(place) for position, place in self.backs.items()},
                             wings=(back(self.wings[0]), back(self.wings[1])))


# By the plan `attack_shape`: 1 is through the forwards, -1 out to the backs.
Drawings = Dict[int, Formation]

# The forwards who are not in the ruck: three to run at the line, three more further out,
# one on the other side of the ruck, one out wide.
AT_A_RUCK: Drawings = {
    # Both groups close to the ruck, a second man on the other side of it, and the full-back at home.
    1: Formation({SH: (0.6, 1.0), FH: (11.5, 9.5), IC: (18.5, 9.5), OC: (25.5, 11.0), FB: (15.0, 21.0)},
                 ((34.0, 12.0), (-11.0, 8.5)),
                 ((7.4, 4.0), (5.8, 5.0), (9.0, 5.0), (14.5, 6.0), (12.9, 7.0), (16.1, 7.0), (-4.0, 4.0), (-6.5, 5.5))),
    0: Formation({SH: (0.6, 1.0), FH: (12.5, 8.5), IC: (24.0, 11.5), OC: (31.0, 12.0), FB: (26.0, 18.0)},
                 ((40.0, 13.0), (-9.0, 8.0)),
                 ((8.5, 5.0), (6.7, 6.2), (10.3, 6.2), (20.5, 9.5), (18.7, 10.5), (22.3, 10.5), (-5.0, 5.0), (33.0, 13.0))),
    # The second group in the middle of the field, and the full-back is one more in the line.
    -1: Formation({SH: (0.6, 1.0), FH: (13.0, 9.0), IC: (21.5, 12.5), OC: (31.0, 14.0), FB: (37.5, 15.5)},
                  ((44.0, 16.0), (-9.0, 9.0)),
                  ((8.7, 5.5), (6.9, 6.7), (10.5, 6.7), (24.5, 10.0), (22.7, 11.0), (26.3, 11.0), (-5.0, 5.5), (36.0, 12.5))),
}

AT_A_SCRUM: Drawings = {
    1: Formation({SH: (-1.8, 1.0), FH: (8.0, 6.5), IC: (14.5, 6.5), OC: (21.5, 7.5), FB: (12.0, 18.0)}, ((33.0, 9.0), (-11.0, 9.0))),
    0: Formation({SH: (-1.8, 1.0), FH: (9.0, 7.0), IC: (18.0, 7.5), OC: (27.0, 8.0), FB: (22.0, 14.0)}, ((38.0, 9.0), (-10.0, 8.0))),
    -1: Formation({SH: (-1.8, 1.0), FH: (10.0, 7.5), IC: (20.0, 8.5), OC: (29.0, 9.5), FB: (36.0, 11.0)}, ((43.0, 12.0), (-10.0, 8.0))),
}

AT_A_LINEOUT: Drawings = {
    1: Formation({SH: (9.0, 3.0), FH: (19.0, 9.5), IC: (26.0, 9.5), OC: (33.5, 10.5), FB: (25.0, 21.0)}, ((49.0, 12.0), (15.0, 13.0))),
    0: Formation({SH: (9.0, 3.0), FH: (21.0, 10.0), IC: (30.0, 10.5), OC: (39.0, 11.0), FB: (34.0, 18.0)}, ((55.0, 12.0), (16.0, 13.0))),
    -1: Formation({SH: (9.0, 3.0), FH: (22.0, 10.5), IC: (32.0, 11.5), OC: (41.5, 12.5), FB: (50.0, 14.0)}, ((59.0, 15.0), (17.0, 13.0))),
}


def drawn(drawings: Drawings, plan: float) -> Formation:
    """For a plan from -1 to 1: so far on the way from the balanced drawing to the one at that end."""
    usual, end, share = drawings[0], drawings[1 if plan > 0 else -1], abs(plan)

    def between(one: Place, other: Place) -> Place:
        return one[0] + (other[0] - one[0]) * share, one[1] + (other[1] - one[1]) * share

    return Formation({position: between(place, end.backs[position]) for position, place in usual.backs.items()},
                     (between(usual.wings[0], end.wings[0]), between(usual.wings[1], end.wings[1])),
                     [between(*places) for places in zip(usual.forwards, end.forwards)])
