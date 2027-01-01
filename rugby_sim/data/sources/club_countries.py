"""In which country a club plays."""

from __future__ import annotations

from typing import Dict, Optional

from .club_registry import ClubEntry

_BY_LEAGUE = {"premiership": "ENG", "top14": "FRA", "pro_d2": "FRA", "currie_cup": "RSA", "japan_league_one": "JPN", "georgia_rugby": "GEO"}
# The others have clubs of several countries. Moana Pasifika belongs to none of them.
_BY_CLUB: Dict[str, str] = {
    **dict.fromkeys(("CON", "LEN", "MUN", "ULS"), "IRE"),
    **dict.fromkeys(("BUL", "LNS", "SHA", "STO"), "RSA"),
    **dict.fromkeys(("CDF", "DRA", "OSP", "SCA"), "WAL"),
    **dict.fromkeys(("EDI", "GLA"), "SCO"),
    **dict.fromkeys(("BEN", "ZEB"), "ITA"),
    **dict.fromkeys(("BLU", "CHF", "CRU", "HIG", "HUR"), "NZL"),
    **dict.fromkeys(("BRU", "FOR", "RED", "WAR", "REB"), "AUS"),
    "DRU": "FIJ",
}


def country_of_club(club: ClubEntry) -> Optional[str]:
    return _BY_CLUB.get(club.code) or _BY_LEAGUE.get(club.league)
