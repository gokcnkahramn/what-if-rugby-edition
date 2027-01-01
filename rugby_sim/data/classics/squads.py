"""Who can be picked in a classic match: both squads as they really were.

- World Cups: everybody in the squads of the tournament.
- Since 2018: everybody who played for the country in that year.
- Tri Nations and Rugby Championship before 2018: both teams of that day, bench included, from the
  page of the season on Wikipedia.
- Six Nations before 2018: the same from `six_nations_lineups.csv`, which was copied from there.
  For the Five Nations (1995 to 1999) Wikipedia only has squads, without positions. The file has
  the squads, and the positions these players are known for.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

from ...models.player import Player
from ..sources.historical_rugby_championship import rugby_championship_page_title
from ..sources.historical_rwc import get_rwc_year_data
from ..sources.known_players import match_day_squad
from ..sources.pool_builder import build_union_pool
from ..sources.season_match_pages import parse_season_matches
from ..sources.wikipedia_squad import fetch_wikitext
from .objectives import ClassicMatch

FIRST_YEAR_OF_THE_DATASET = 2018
_LINEUPS_FILE = Path(__file__).with_name("six_nations_lineups.csv")
_OTHER_CODES = {"ZAF": "RSA"}  # South Africa on some pages

# Position code and name, in the order of the shirts.
Listed = List[Tuple[str, str]]


def resolve_pools(match: ClassicMatch) -> Tuple[List[Player], List[Player]]:
    """The squad of `home` and that of `away`. Raises ValueError if the page can't be read."""
    if match.tournament == "rwc":
        _draw, squads = get_rwc_year_data(match.year)
        return squads[match.home_name], squads[match.away_name]
    if match.year >= FIRST_YEAR_OF_THE_DATASET:
        return tuple(build_union_pool(code, season=str(match.year)) for code in (match.home_code, match.away_code))
    if match.tournament == "six_nations":
        listed, source = _six_nations_lineups()[match.year], f"{'Five' if match.year < 2000 else 'Six'} Nations squad"
    else:
        listed = _rugby_championship_lineups(match.year, match.date, match.home_code, match.away_code)
        source = f"{'Tri Nations Series' if match.year < 2012 else 'Rugby Championship'} match line-up"
    return tuple(match_day_squad(listed[code], name, match.year, f"{match.year} {source}")
                 for code, name in ((match.home_code, match.home_name), (match.away_code, match.away_name)))


@lru_cache(maxsize=None)
def _six_nations_lineups() -> Dict[int, Dict[str, Listed]]:
    lineups: Dict[int, Dict[str, Listed]] = defaultdict(lambda: defaultdict(list))
    with open(_LINEUPS_FILE, encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            lineups[int(row["year"])][row["country"]].append((row["position"], row["player"]))
    return lineups


@lru_cache(maxsize=None)
def _rugby_championship_lineups(year: int, day: str, *countries: str) -> Dict[str, Listed]:
    page, played = rugby_championship_page_title(year), date.fromisoformat(day)
    for match in parse_season_matches(fetch_wikitext(page) or ""):
        lineups = {_OTHER_CODES.get(code, code): _listed(lineup)
                   for code, lineup in ((match.home_code, match.home_lineup), (match.away_code, match.away_lineup))}
        if f"{played.day} {played:%B %Y}" in match.date and set(lineups) == set(countries):
            return lineups
    raise ValueError(f"The page {page!r} has no line-ups of {' and '.join(countries)} on {day}.")


def _listed(lineup: Iterable) -> Listed:
    return [(entry.position_code, entry.name) for entry in lineup]
