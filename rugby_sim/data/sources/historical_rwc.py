"""Historical Rugby World Cup squads (professional era, 1995-) from
Wikipedia's dedicated "`<year>` Rugby World Cup squads" pages.

Why this is feasible at all: `rugbydata` (our real box-score source) only
covers 2018-2026 - nowhere near 1995, so there's no live stats source for
these eras. But every professional-era World Cup has a Wikipedia page
built from the *exact same* `{{nat rs player|pos=...|name=...|caps=...}}`
template `wikipedia_squad.parse_current_squad` already parses for current
national squads - just organized as `==Pool A==` -> `===<Team>===`
subsections for ~20 teams on one page, instead of one team's "Current
squad" section. Confirmed live for 1995 and 2003 (both match this format).

How good somebody was: `known_players.historical_player`.
"""

from __future__ import annotations

import re
from typing import Dict, List

from ...models.player import Player
from .kept_on_disk import kept_on_disk
from .known_players import historical_player
from .position_mapping import with_unknown_twin
from .missing_sources import remembered
from .wiki_table_utils import split_wiki_row_cells, table_rows
from .wikipedia_squad import POS_CODE_MAP, everybody_once, fetch_wikitext, listed_player

# Every professional-era (1995-) Rugby World Cup edition, confirmed live to
# have a "`<year>` Rugby World Cup squads" Wikipedia page in the expected
# `{{nat rs player}}` format - see plan item 11, Phase 2 (verification
# only, no new code needed once the 2003 pilot worked).
AVAILABLE_RWC_YEARS = [1995, 1999, 2003, 2007, 2011, 2015, 2019, 2023]


def rwc_squads_page_title(year: int) -> str:
    return f"{year} Rugby World Cup squads"


def fetch_rwc_squads_wikitext(year: int):
    return fetch_wikitext(rwc_squads_page_title(year))


def parse_rwc_squads(wikitext: str) -> Dict[str, Dict[str, List[dict]]]:
    """Walks `==Pool X==` / `===Team===` headers, collecting the same
    `{{nat rs player}}` entries `parse_current_squad` extracts from a
    single "Current squad" section - here, once per team on the page.
    Returns `{pool_name: {team_name: [entries]}}`."""
    pools: Dict[str, Dict[str, List[dict]]] = {}
    current_pool = None
    current_team = None

    level2_heading = re.compile(r"^==([^=].*?)==\s*$")
    level3_heading = re.compile(r"^===\s*([^=]+?)\s*===\s*$")

    for line in wikitext.splitlines():
        stripped = line.strip()

        m2 = level2_heading.match(stripped)
        if m2:
            title = m2.group(1).strip()
            if title.lower().startswith("pool"):
                current_pool = title
                pools.setdefault(current_pool, {})
            else:
                current_pool = None
            current_team = None
            continue

        if current_pool:
            m3 = level3_heading.match(stripped)
            if m3:
                current_team = m3.group(1).strip()
                pools[current_pool][current_team] = []
                continue

        if current_pool and current_team:
            pools[current_pool][current_team].append(listed_player(line))

    return {pool: {team: everybody_once(listed) for team, listed in teams.items()} for pool, teams in pools.items()}


def rwc_statistics_page_title(year: int) -> str:
    return f"{year} Rugby World Cup statistics"


def fetch_rwc_statistics_wikitext(year: int):
    return fetch_wikitext(rwc_statistics_page_title(year))




# What the columns of its tables are called, not the same every year.
_SCORER_COLUMNS = {
    "played": ("Played",),
    "tries": ("Tries",),
    "conversions": ("Conversions", "Conv"),
    "penalties": ("Penalties",),
    "drop_goals": ("Drop goals",),
    "points": ("Total points",),
}


def parse_rwc_tournament_stats(wikitext: str) -> Dict[str, dict]:
    """{name in small letters: {played, tries, conversions, penalties, drop_goals, points}} from
    the page "<year> Rugby World Cup statistics", which has one table of the best point scorers
    and one of the best try scorers. Without what a table doesn't say."""
    stats: Dict[str, dict] = {}
    lines = wikitext.splitlines()
    wanted = False
    for i, line in enumerate(lines):
        low = line.strip().lower()
        if "point scorers" in low or "try scorers" in low:
            wanted = True
        elif low.startswith("==") and "scorers" not in low:
            wanted = False
        if wanted and low.startswith("{|"):
            _note_scorers(lines[i + 1:], stats)
            wanted = False
    return stats


def _note_scorers(table: List[str], stats: Dict[str, dict]) -> None:
    columns, rows = table_rows(table)
    for row in rows:
        cells = split_wiki_row_cells(row)
        by_column = dict(zip(columns, cells))
        name = by_column.get("Player", cells[0] if cells else "").strip()
        if not name:
            continue
        entry = stats.setdefault(name.lower(), {})
        for what, names in _SCORER_COLUMNS.items():
            digits = re.sub(r"[^\d]", "", next((by_column[one] for one in names if one in by_column), ""))
            if digits:
                entry[what] = int(digits)


@remembered
def get_rwc_tournament_stats(year: int) -> Dict[str, dict]:
    """The `parse_rwc_tournament_stats` result for one RWC
    edition's "`<year>` Rugby World Cup statistics" page. Returns `{}` if
    the page doesn't exist or didn't parse (never raises - this is a bonus
    nudge, not a required input)."""
    wikitext = fetch_rwc_statistics_wikitext(year)
    return parse_rwc_tournament_stats(wikitext) if wikitext else {}


def build_historical_pool(year: int, nation: str, entries: List[dict]) -> List[Player]:
    tournament_stats = get_rwc_tournament_stats(year)
    pool = []
    for entry in entries:
        if entry["pos"] in POS_CODE_MAP:
            name = entry["name"]
            pool.append(historical_player(
                name, nation, with_unknown_twin(POS_CODE_MAP[entry["pos"]]), year, f"{year} Rugby World Cup squad",
                caps=entry["caps"], scored=tournament_stats.get(name.lower())))
    return pool


@remembered
@kept_on_disk
def get_rwc_year_data(year: int) -> tuple:
    """Returns `(pools, squads)` for one World Cup edition:
    `pools` = `{pool_name: [team_name, ...]}` (the real historical draw,
    read straight off the squads page's own structure - nothing hand-entered);
    `squads` = `{team_name: [Player, ...]}`."""
    wikitext = fetch_rwc_squads_wikitext(year)
    if not wikitext:
        raise ValueError(f"No squads page found for the {year} Rugby World Cup.")
    parsed = parse_rwc_squads(wikitext)
    if not parsed:
        raise ValueError(f"Squads page for {year} didn't parse into any pools - format may differ.")

    pools: Dict[str, List[str]] = {}
    squads: Dict[str, List[Player]] = {}
    for pool_name, teams in parsed.items():
        pools[pool_name] = list(teams.keys())
        for team_name, entries in teams.items():
            squads[team_name] = build_historical_pool(year, team_name, entries)

    return pools, squads
