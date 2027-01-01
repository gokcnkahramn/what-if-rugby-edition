"""How players change from one year to the next, where the data doesn't say so itself.

The numbers are what our own ratings of 2022 to 2026 show for players whose birthday is
known: they get better until about 24 and slowly worse from about 27. From 33 on more of them
are gone a year later than only change to a league we don't follow.
"""

from __future__ import annotations

import random
from dataclasses import fields, replace
from typing import Optional, Tuple

from ..data.birth_dates import age_on
from ..data.sources.match_history import era_label
from ..models.attributes import Attributes
from ..models.player import Player

_BIRTHDAYS_BY = "0901"
# (up to this age, the change of his rating in a year)
_CHANGE: Tuple[Tuple[int, float], ...] = ((20, 1.0), (24, 0.4), (26, 0.0), (28, -0.15), (34, -0.4), (99, -1.0))
_LUCK = 1.2  # by so much some do better than others
# (up to this age, how many stop in a year)
_STOPS: Tuple[Tuple[int, float], ...] = ((32, 0.0), (34, 0.10), (36, 0.25), (99, 0.40))


def age_in(player: Player, year: int) -> Optional[int]:
    """At the beginning of a season."""
    return age_on(player, f"{year}{_BIRTHDAYS_BY}")


def _at(age: int, table: Tuple[Tuple[int, float], ...]) -> float:
    return next(value for up_to, value in table if age <= up_to)


def grown_older(player: Player, was_in: int, year: int) -> Optional[Player]:
    """`player` is as he was in the season `was_in`. None if he has stopped by `year`. It is
    always the same for the same player. Somebody whose age isn't known stays as he is."""
    if was_in >= year:
        return player
    age, change = age_in(player, was_in), 0.0
    for season in range(was_in, year) if age is not None else ():
        chance = random.Random(f"{player.key} {season}")
        if chance.random() < _at(age, _STOPS):
            return None
        change += _at(age, _CHANGE) + chance.gauss(0, _LUCK)
        age += 1
    return replace(player, attributes=_changed(player, change), era=era_label(str(year)))


def _changed(player: Player, points: float) -> Attributes:
    """Every ability by the same share, so that his rating changes by so many points. They are
    whole numbers: what is left over decides how likely the next one is, or small changes would
    never add up."""
    share, chance = max(0.5, 1 + points / player.best_rating), random.Random(f"{player.key} {points}")
    return Attributes(**{
        one.name: value if one.name == "versatility" else int(value * share + chance.random())
        for one in fields(player.attributes) for value in [getattr(player.attributes, one.name)]
    }).clamp()
