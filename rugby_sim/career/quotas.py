"""How many foreign players a club may have.

The real rules ask where somebody was trained (JIFF in France) or for which country he may
play. We only know his nationality, or else where he really plays (`Player.counts_for`). The
Premiership has no such limit for a squad, only an average for the 23 of a match
(`tournament/home_grown.py`), neither has Japan (its categories can't be told from the data),
nor have Fijian Drua and Moana Pasifika.
"""

from __future__ import annotations

from typing import Iterable, Optional

from ..data.sources.club_countries import country_of_club
from ..data.sources.club_registry import CLUBS_BY_CODE
from ..models.player import Player

_LIMIT = {"FRA": 13, "IRE": 3, "RSA": 5, "WAL": 5, "SCO": 6, "ITA": 6, "NZL": 3, "AUS": 3}


def home_country(club_code: str) -> Optional[str]:
    """None for a club without a limit."""
    country = country_of_club(CLUBS_BY_CODE[club_code])
    return country if country in _LIMIT else None


def is_foreign(player: Player, club_code: str) -> bool:
    home = home_country(club_code)
    return home is not None and player.counts_for not in (home, None)


def foreigners(squad: Iterable[Player], club_code: str) -> int:
    return sum(is_foreign(player, club_code) for player in squad)


def foreign_limit(club_code: str, had: int = 0) -> Optional[int]:
    """`had`: how many the club had before the window opened. Many clubs have more than the
    limit, players who were trained in the country. They may replace them, not add to them."""
    home = home_country(club_code)
    return None if home is None else max(_LIMIT[home], had)


def has_room_for(player: Player, squad: Iterable[Player], club_code: str, had: int = 0) -> bool:
    limit = foreign_limit(club_code, had)
    return limit is None or not is_foreign(player, club_code) or foreigners(squad, club_code) < limit
