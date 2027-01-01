"""What Wikipedia has about the clubs: who is in a league this season, and the squad on the page
of a club.

The season pages of the Premiership, the Top 14 and the URC have a table with a link to every
club. The one of Super Rugby Pacific calls the clubs by a template, `{{Rut|Brumbies}}`, and
`SUPER_RUGBY_TEAM_TITLES` has the page that template links to.

A club lists its senior squad by position, one line for each player:

    {{Rugby union squad start}}
    '''Props'''
    {{RU squad player|ENG|[[Name]]|cap=y}}
    {{Rugby union squad end}}

`ENG` is the country he plays or could play for, and only who has played for it has `cap=y`.
"""

from __future__ import annotations

import re
from typing import Dict, List

from ...models.position import Position
from .person_names import plain_name
from .wikipedia_squad import fetch_wikitext

# A heading on the page of a club -> our position. It doesn't tell a pair apart, see
# `position_mapping.with_unknown_twin`.
CLUB_POS_HEADING_MAP = {
    "Props": Position.LOOSEHEAD_PROP,
    "Hookers": Position.HOOKER,
    "Locks": Position.LOCK_1,
    "Back row": Position.BLINDSIDE_FLANKER,
    "Scrum-halves": Position.SCRUM_HALF,
    "Fly-halves": Position.FLY_HALF,
    "Centres": Position.INSIDE_CENTRE,
    "Wings": Position.LEFT_WING,
    "Fullbacks": Position.FULLBACK,
}

LEAGUE_PAGES: Dict[str, str] = {
    "premiership": "2025–26 Premiership Rugby",
    "top14": "2025–26 Top 14 season",
    "urc": "2025–26 United Rugby Championship",
}
SUPER_RUGBY_SEASON_PAGE = "2026 Super Rugby Pacific season"
SUPER_RUGBY_TEAM_TITLES: Dict[str, str] = {
    "Brumbies": "ACT Brumbies",
    "Force": "Western Force",
    "Reds": "Queensland Reds",
    "Waratahs": "New South Wales Waratahs",
    "Drua": "Fijian Drua",
    "Blues": "Blues (Super Rugby)",
    "Chiefs": "Chiefs (Super Rugby)",
    "Crusaders": "Crusaders (rugby union)",
    "Highlanders": "Highlanders (rugby union)",
    "Hurricanes": "Hurricanes (rugby union)",
    "Moana Pasifika": "Moana Pasifika",  # its page has no squad in this form
}

# {{RU squad player|<country>|<name>|...}}, the name can be a link or a template.
_SQUAD_LINE = re.compile(r"\{\{RU squad player\|([A-Za-z]{2,3})\|((?:\[\[[^\]]*\]\]|\{\{[^{}]*\}\}|[^|{}\[\]])+)")


def fetch_league_club_names(league_key: str) -> List[str]:
    """The pages of the clubs that are in this league now, [] if nobody knows."""
    return _linked_teams(_page(LEAGUE_PAGES[league_key])) if league_key in LEAGUE_PAGES else []


def fetch_super_rugby_club_titles() -> List[str]:
    """The same for Super Rugby Pacific, without a team that is new in it."""
    names = parse_super_rugby_team_names(_page(SUPER_RUGBY_SEASON_PAGE))
    return [SUPER_RUGBY_TEAM_TITLES[name] for name in names if name in SUPER_RUGBY_TEAM_TITLES]


def _page(title: str) -> str:
    try:
        return fetch_wikitext(title) or ""
    except Exception:  # one league less, the others don't suffer from it
        return ""


def _linked_teams(wikitext: str) -> List[str]:
    """The first link in the first cell of every row of the table under "Teams"."""
    _before, _heading, below = re.split(r"(== ?Teams ?==)", wikitext, maxsplit=1) if "Teams" in wikitext else ("", "", "")
    table = below[below.find("{|"):].split("\n|}")[0] if "{|" in below else ""
    titles = []
    for row in table.split("\n|-")[1:]:
        cells = [line for line in map(str.strip, row.splitlines()) if line.startswith("|") and not line.startswith(("|-", "|+"))]
        link = re.search(r"\[\[([^|\]]+)", cells[0]) if cells else None
        if link:
            titles.append(link.group(1).strip())
    return list(dict.fromkeys(titles))


def parse_super_rugby_team_names(wikitext: str) -> List[str]:
    _before, _heading, below = wikitext.partition("==Teams and personnel==")
    section = re.split(r"\n==[^=\n][^\n]*==\s*\n", below)[0]
    return list(dict.fromkeys(name.strip() for name in re.findall(r"\{\{Rut\|([^|}]+)", section)))


def parse_senior_squad(wikitext: str) -> List[dict]:
    """[{nat, name, pos, capped}]. The squad is the first block below "Current squad", or the
    first of the page where that heading has another name (Bath, Munster, Pau). Academies and
    the women's team come after it. Without its end (Toulouse) it ends at the next heading."""
    start = wikitext.find("{{Rugby union squad start", max(wikitext.find("Current squad"), 0))
    end = wikitext.find("{{Rugby union squad end", start)
    if start == -1 or end == -1:
        return []
    entries, position = [], None
    for line in wikitext[start:end].split("\n==")[0].splitlines():
        heading = re.match(r"'''([^']+)'''", line.strip())
        if heading:
            position = heading.group(1).strip()
            continue
        player = _SQUAD_LINE.search(line)
        name = plain_name(player.group(2)) if player else ""
        if name and position:
            entries.append({"nat": player.group(1), "name": name, "pos": position, "capped": bool(re.search(r"\|cap=y(es)?\b", line))})
    return entries
