"""Historical Rugby Championship / Tri Nations full-season replay
(1996-2025) - the real per-match lineup tables and real chronological
fixture order parsed straight off each season's own Wikipedia article (see
`season_match_pages.py`'s own module docstring for why this works and
what's confirmed). There is no separate "squads" page for this
competition at all (unlike Six Nations) - the season article alone is a
complete, real source for both the roster and the fixture list.

Verified live (this session), every single year 1996-2025: a real
`{{Rugbybox|...}}` block per match plus a real two-team position-coded
lineup table immediately after it. 2026 is deliberately NOT in
`AVAILABLE_RUGBY_CHAMPIONSHIP_YEARS` - the Rugby Championship wasn't held
that year (absorbed into the new Nations Championship), not a parsing gap.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

from ...models.player import Player
from .kept_on_disk import kept_on_disk
from .known_players import match_day_squad
from .missing_sources import remembered
from .season_match_pages import parse_season_matches
from .wikipedia_squad import fetch_wikitext

AVAILABLE_RUGBY_CHAMPIONSHIP_YEARS = list(range(1996, 2026))

_CODE_TO_NATION = {
    "NZL": "New Zealand", "AUS": "Australia",
    # South Africa is tagged "RSA" most years but "ZAF" (ISO code) on some
    # pages (confirmed live: 2015) - both real, both meant the same team.
    "RSA": "South Africa", "ZAF": "South Africa",
    "ARG": "Argentina",
}
def rugby_championship_page_title(year: int) -> str:
    return f"{year} Tri Nations Series" if year < 2012 else f"{year} Rugby Championship"


def _pool_from_lineups(year: int, nation: str, entries) -> List[Player]:
    """Everybody in one of the nation's match-day squads of that season."""
    competition = "Tri Nations Series" if year < 2012 else "Rugby Championship"
    listed = ((entry.position_code, entry.name) for entry in entries)
    return match_day_squad(listed, nation, year, f"{year} {competition} match-day squad")


@remembered
@kept_on_disk
def get_rugby_championship_year_data(year: int) -> Tuple[Dict[str, List[Player]], List[Tuple[str, str, int, int]]]:
    """Returns `(squads, fixtures)` for one real Tri Nations/Rugby
    Championship edition: `squads` = `{nation: [Player, ...]}` (every real
    team that played this season - 3 for 1996-2011 Tri Nations, 4 from
    2012's Rugby Championship onward, since Argentina joined that year);
    `fixtures` = `[(home_nation, away_nation, home_score, away_score), ...]`
    in the REAL chronological order the matches were actually played."""
    matches = parse_season_matches(fetch_wikitext(rugby_championship_page_title(year)))
    if not matches:
        raise ValueError(f"{rugby_championship_page_title(year)} didn't parse into any real matches.")
    entries_by_nation: Dict[str, dict] = {}
    fixtures: List[Tuple[str, str, int, int]] = []
    for m in matches:
        home = _CODE_TO_NATION.get(m.home_code)
        away = _CODE_TO_NATION.get(m.away_code)
        for code, nation, lineup in ((m.home_code, home, m.home_lineup), (m.away_code, away, m.away_lineup)):
            if nation is None:
                continue
            bucket = entries_by_nation.setdefault(nation, {})
            for e in lineup:
                bucket.setdefault(e.name, e)  # first real sighting wins, no duplicate players
        if home is not None and away is not None and m.home_score is not None and m.away_score is not None:
            fixtures.append((home, away, m.home_score, m.away_score))

    squads = {
        nation: _pool_from_lineups(year, nation, entries.values())
        for nation, entries in entries_by_nation.items()
    }
    # Not a fixed "3 before 2012, 4 after" count: 2020's real Rugby
    # Championship genuinely had only 3 teams (South Africa withdrew,
    # COVID-19) - a real historical fact, not a parsing gap, so the floor
    # here is just "a genuine competition happened" (>= 3 real full
    # squads), never a hardcoded expectation of who took part.
    if len(squads) < 3 or any(len(p) < 15 for p in squads.values()) or not fixtures:
        raise ValueError(
            f"{rugby_championship_page_title(year)} didn't parse into all real teams' full real "
            "lineups and a real fixture list - format may differ."
        )
    return squads, fixtures
