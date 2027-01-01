"""The leagues of the clubs: who plays in them in which season, in which months, and their ids
in the match log of rugbydata. The clubs themselves are in `club_list.py`."""

from __future__ import annotations

from typing import Dict, List, Set

from .club_list import CLUB_REGISTRY, ClubEntry

# Cups with clubs of several leagues. No club has one of them as its `league`.
EUROPEAN_CUP_KEYS: List[str] = ["champions_cup", "challenge_cup"]

LEAGUE_DISPLAY_NAMES: Dict[str, str] = {
    "premiership": "Premiership Rugby",
    "top14": "Top 14",
    "urc": "United Rugby Championship",
    "super_rugby": "Super Rugby Pacific",
    "champions_cup": "European Rugby Champions Cup",
    "challenge_cup": "EPCR Challenge Cup",
    "currie_cup": "Currie Cup",
    "georgia_rugby": "Georgian Rugby",
    "pro_d2": "Pro D2",
    "japan_league_one": "Japan Rugby League One",
}

# In the match log. The same every year.
LEAGUE_COMPETITION_IDS: Dict[str, List[str]] = {
    "premiership": ["1b875d20"],
    "top14": ["d0f3c9d2"],
    "urc": ["ab1bbd78"],
    "super_rugby": ["cacc1678"],
    "champions_cup": ["38d2154f"],
    "challenge_cup": ["deb277b2"],
    "currie_cup": ["62772efd"],
    # Black Lion's league isn't in the log, only its matches in the Challenge Cup.
    "georgia_rugby": ["deb277b2"],
    # Biarritz also played in the Top 14 and in the Challenge Cup. That says more about its players.
    "pro_d2": ["91f4b76e", "d0f3c9d2", "deb277b2"],
    "japan_league_one": ["5aa5983c"],
}

_AUTUMN_TO_SUMMER = {"09", "10", "11", "12", "01", "02", "03", "04", "05", "06"}
# When its matches are played, by the dates in the log.
LEAGUE_SEASON_MONTHS: Dict[str, Set[str]] = {
    "premiership": _AUTUMN_TO_SUMMER,
    "top14": _AUTUMN_TO_SUMMER | {"08"},
    "urc": _AUTUMN_TO_SUMMER,
    "super_rugby": {"02", "03", "04", "05", "06"},
    "champions_cup": {"12", "01", "02", "03", "04", "05"},
    "challenge_cup": {"12", "01", "02", "03", "04", "05"},
    "currie_cup": {"03", "04", "05", "06", "07", "08", "09"},
    "georgia_rugby": _AUTUMN_TO_SUMMER,
    "pro_d2": _AUTUMN_TO_SUMMER | {"08"},
    "japan_league_one": {"12", "01", "02", "03", "04", "05", "06"},
}

CLUBS_BY_CODE: Dict[str, ClubEntry] = {club.code: club for club in CLUB_REGISTRY}
CLUBS_BY_LEAGUE: Dict[str, List[ClubEntry]] = {}
for _club in CLUB_REGISTRY:
    CLUBS_BY_LEAGUE.setdefault(_club.league, []).append(_club)


def clubs_active_in_season(league_key: str, season: str) -> List[ClubEntry]:
    """Who was in this league in the season that began in `season`. Use it instead of
    `CLUBS_BY_LEAGUE`, which also has the clubs of every other year."""
    return [
        club for club in CLUBS_BY_LEAGUE.get(league_key, [])
        if (club.first_season or season) <= season <= (club.last_season or season) and season not in club.excluded_seasons
    ]
