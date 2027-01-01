"""Who goes up and who goes down after a season of one of the two French leagues. No other
league in the data has a second one below it.

What really happened stays as it was wherever the game didn't decide it: only the last club
of the user's Top 14 goes down instead of the one that really did, and only the champion of
his Pro D2 comes up instead of the one that really did.
"""

from __future__ import annotations

from typing import Dict, Mapping, Optional, Sequence

from ..tournament.season_plan import UP_AND_DOWN, changed_places, clubs_of

FIRST, SECOND = "top14", "pro_d2"


def places_next_year(
    league: str, year: int, table: Sequence[str], champion: Optional[str], my_club: str,
    places: Mapping[str, str], levels: Mapping[str, float],
) -> Dict[str, str]:
    """`places` (see `plan_for_a_club`) after the season `year`. `table`: of the user's league as
    it ended, the best first. `levels`: how good the clubs are next year, for when nobody really
    went up or down."""
    if league not in UP_AND_DOWN:
        return dict(places)
    now, then = (set(clubs_of(FIRST, one, places)) for one in (year, year + 1))
    went_down, came_up = (next(iter(sorted(clubs)), None) for clubs in (now - then, then - now))
    if league == SECOND:
        return _swapped(places, champion or table[0], came_up or min(now, key=lambda club: levels.get(club, 0)))
    second = clubs_of(SECOND, year + 1, places)
    if second:
        return _swapped(places, table[-1], went_down or max(second, key=lambda club: levels.get(club, 0)))
    # Nobody knows the matches of the second league in that year, so the user's club stays.
    return _swapped(places, my_club, came_up) if my_club == went_down and came_up else dict(places)


def _swapped(places: Mapping[str, str], one: str, other: str) -> Dict[str, str]:
    return dict(places) if one == other else changed_places(places, {one: other})
