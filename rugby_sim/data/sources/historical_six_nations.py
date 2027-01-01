"""Historical Six Nations Championship squads (2009-2021) from Wikipedia's
dedicated "`<year>` Six Nations Championship squads" pages, PLUS (new,
below) full-season real-fixture-order replay for 2000-2008 via the main
season article's own per-match `{{Rugbybox}}` + lineup-table format (see
`season_match_pages.py`) - a genuinely richer real source for those years:
real chronological match order (this module's own 2009-2021 path has no
real order at all, since the separate squads page it reads has no
fixture list), not just a synthetic round-robin shape.

Why this range: pages for this competition exist back further, but earlier
ones (checked live: 2000-2008) list players as a bare numbered wikilink
list with **no position** at all (`# [[Jonny Wilkinson]]`), which our
position-based drafting can't use - they only switch to the same
`{{nat rs player|pos=...}}` template the World Cup/current-squad pipelines
already parse from 2009 onward (verified live for 2009-2025). 2022 onward
is already covered by the *current* pipeline (`pool_builder.py`, real
rugbydata stats), so this module's useful range is 2009-2021.

Format differs from the World Cup squads page in two ways that matter for
parsing:
- No pool grouping - just one `==<Team>==` heading per team, six of them.
- The name field's own template is inconsistent year to year (confirmed
  live, 2009-2021): some editions use the same `{{sortname|First|Last}}`
  the World Cup squads pages use, others a plain wikilink
  (`name=[[Jonny Wilkinson]]` or `name=[[Alex Corbisiero|Corbisiero]]`) -
  both are tried per player line, falling back to the full display name
  (no separate first/last split needed for the wikilink case).

Ratings follow the same honest convention as `historical_rwc.py`: real
stats via name cross-reference into rugbydata wherever a career overlaps
2018+, position-archetype scaled by union strength otherwise.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from ...models.player import Player
from .kept_on_disk import kept_on_disk
from .known_players import historical_player, match_day_squad
from .position_mapping import with_unknown_twin
from .missing_sources import remembered
from .season_match_pages import parse_season_matches
from .wikipedia_squad import POS_CODE_MAP, everybody_once, fetch_wikitext, listed_player

# Verified live: 2009-2025 all use the `{{nat rs player|pos=...}}` template
# throughout; 2022+ is already covered by the current-season pipeline (real
# rugbydata stats), so only the pre-rugbydata years are exposed here.
AVAILABLE_SIX_NATIONS_YEARS = list(range(2000, 2022))

_SIX_NATIONS_TEAMS = ("England", "France", "Ireland", "Italy", "Scotland", "Wales")
_CODE_TO_TEAM = {"ENG": "England", "FRA": "France", "IRE": "Ireland", "ITA": "Italy", "SCO": "Scotland", "WAL": "Wales"}

_team_heading = re.compile(r"^==\s*(?:\[\[[^\]|]*\|)?([A-Za-z]+)\]?\]?\s*==\s*$")
# Some editions (e.g. 2014) use a flag template instead of the plain name:
# `=={{Ru|ENG}}==` or `=={{Ru|FRA|1974}}==`.
_team_heading_flag = re.compile(r"^==\s*\{\{[Rr]u\|([A-Za-z]+)(?:\|[^}]*)?\}\}\s*==\s*$")


def six_nations_squads_page_title(year: int) -> str:
    return f"{year} Six Nations Championship squads"


def fetch_six_nations_squads_wikitext(year: int):
    return fetch_wikitext(six_nations_squads_page_title(year))


def parse_six_nations_squads(wikitext: str) -> Dict[str, List[dict]]:
    """Walks `==<Team>==` headers, collecting `{{nat rs player}}` entries
    for each of the six teams. Returns `{team_name: [entry, ...]}`."""
    teams: Dict[str, List[dict]] = {}
    current_team = None

    for line in wikitext.splitlines():
        stripped = line.strip()
        m_flag = _team_heading_flag.match(stripped)
        m = _team_heading.match(stripped) if not m_flag else None
        if m_flag or m:
            candidate = _CODE_TO_TEAM.get(m_flag.group(1).upper()) if m_flag else m.group(1).strip()
            if candidate in _SIX_NATIONS_TEAMS:
                current_team = candidate
                teams.setdefault(current_team, [])
            else:
                current_team = None
            continue

        if current_team:
            teams[current_team].append(listed_player(line))

    return {team: everybody_once(listed) for team, listed in teams.items()}


def build_historical_six_nations_pool(year: int, nation: str, entries: List[dict]) -> List[Player]:
    return [
        historical_player(entry["name"], nation, with_unknown_twin(POS_CODE_MAP[entry["pos"]]), year,
                          f"{year} Six Nations Championship squad", caps=entry["caps"])
        for entry in entries if entry["pos"] in POS_CODE_MAP
    ]


@remembered
@kept_on_disk
def get_six_nations_year_data(year: int) -> Dict[str, List[Player]]:
    """Returns `{team_name: [Player, ...]}` for one Six Nations edition -
    all six teams, a fixed field for this competition (unlike the World
    Cup's varying participant list). For 2000-2008, this now dispatches to
    the real-fixture-order season-page path below; for 2009-2021 it's the
    original squads-page path (no real match order survives there)."""
    if 2000 <= year < 2009:
        return _get_six_nations_year_squads_from_season_page(year)

    wikitext = fetch_six_nations_squads_wikitext(year)
    if not wikitext:
        raise ValueError(f"No squads page found for the {year} Six Nations Championship.")
    parsed = parse_six_nations_squads(wikitext)
    if not parsed or any(not entries for entries in parsed.values()):
        raise ValueError(
            f"Squads page for {year} didn't parse cleanly into all six teams - format may differ."
        )

    return {
        team_name: build_historical_six_nations_pool(year, team_name, entries)
        for team_name, entries in parsed.items()
    }


# ---------------------------------------------------------------------------
# 2000-2008: real per-match lineup tables + real fixture order, straight off
# the main "`<year>` Six Nations Championship" season article (NOT the
# separate squads page above) - see `season_match_pages.py`'s own module
# docstring for why this is both available and a strictly richer real
# source for these years. Verified live for all of 2000-2008 (one postponed
# fixture in 2002 aside, confirmed a real, not a parsing, gap).

_CODE_TO_SIX_NATIONS_TEAM = _CODE_TO_TEAM


def _season_page_title(year: int) -> str:
    return f"{year} Six Nations Championship"


def _pool_from_lineups(year: int, nation: str, entries) -> List[Player]:
    """Everybody in one of the nation's match-day squads of that season."""
    listed = ((entry.position_code, entry.name) for entry in entries)
    return match_day_squad(listed, nation, year, f"{year} Six Nations Championship match-day squad")


@remembered
def _get_six_nations_season_matches(year: int):
    matches = parse_season_matches(fetch_wikitext(_season_page_title(year)))
    if not matches:
        raise ValueError(f"{_season_page_title(year)} didn't parse into any real matches.")
    return matches


def _get_six_nations_year_squads_from_season_page(year: int) -> Dict[str, List[Player]]:
    matches = _get_six_nations_season_matches(year)
    entries_by_nation: Dict[str, dict] = {}
    for m in matches:
        for code, lineup in ((m.home_code, m.home_lineup), (m.away_code, m.away_lineup)):
            nation = _CODE_TO_SIX_NATIONS_TEAM.get(code)
            if nation is None:
                continue
            bucket = entries_by_nation.setdefault(nation, {})
            for e in lineup:
                bucket.setdefault(e.name, e)  # first real sighting wins, no duplicate players
    squads = {
        nation: _pool_from_lineups(year, nation, entries.values())
        for nation, entries in entries_by_nation.items()
    }
    if len(squads) < 6 or any(len(p) < 15 for p in squads.values()):
        raise ValueError(
            f"{_season_page_title(year)} didn't parse into all six teams' full real lineups - format may differ."
        )
    return squads


def get_six_nations_year_fixtures(year: int) -> Optional[List[Tuple[str, str, int, int]]]:
    """The REAL chronological fixture list for a 2000-2008 edition -
    `(home_nation, away_nation, home_score, away_score)` in real page
    order - or `None` for a year that only has the squads-page path (no
    real order recoverable there, see `get_six_nations_year_data`'s own
    docstring). A match this project's own simulation doesn't need the
    REAL score for (only the real pairing/order matters for replay), kept
    here anyway since it's free and useful for display."""
    if not (2000 <= year < 2009):
        return None
    matches = _get_six_nations_season_matches(year)
    fixtures = []
    for m in matches:
        home = _CODE_TO_SIX_NATIONS_TEAM.get(m.home_code)
        away = _CODE_TO_SIX_NATIONS_TEAM.get(m.away_code)
        if home is None or away is None or m.home_score is None or m.away_score is None:
            continue
        fixtures.append((home, away, m.home_score, m.away_score))
    return fixtures
