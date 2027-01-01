"""Reads squads from Wikipedia, for unions the dataset has no full 2026 squad of.

National-team pages (Georgia, Spain, Namibia, Samoa, ... all alike) have a
"Current squad" section with one line per player:
`{{nat rs player|pos=HK|name={{sortname|Luka|Goginava}}|age=...|caps=8|club=...}}`.
That gives the name, the position, the caps and the club, but nothing about
how good somebody is: `known_players.py` finds that out.
"""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from ...atomic_write import write_atomic
from ...models.player import Player, person_key
from ...models.position import Position
from .attribute_mapping import DEFAULT_UNION_STRENGTH, UNION_STRENGTH
from .kept_on_disk import kept_on_disk
from .known_players import HOW_RATED, rate
from .missing_sources import source_missing
from .online import open_url
from .peer_groups import international_peers
from .person_names import plain_name
from .position_mapping import with_unknown_twin
from .rugby_data_client import CACHE_DIR
from .union_registry import UNION_REGISTRY
from .wiki_table_utils import clean_wiki_cell

logger = logging.getLogger(__name__)

WIKI_API = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "what-if-rugby-edition/0.1 (educational hobby project; no API key)"
WIKI_CACHE_DIR = CACHE_DIR / "wikipedia"

# Wikipedia pos= codes -> our Position enum. Several real-world distinctions
# (loosehead/tighthead, lock 4/5, left/right wing, inside/outside centre)
# aren't in the template, so these map to one representative slot each -
# same limitation as the rugbydata-derived pools, draft into either freely.
POS_CODE_MAP = {
    "HK": Position.HOOKER,
    "PR": Position.LOOSEHEAD_PROP,
    "LK": Position.LOCK_1,
    "FL": Position.BLINDSIDE_FLANKER,
    "BR": Position.BLINDSIDE_FLANKER,
    "N8": Position.NUMBER_8,
    "SH": Position.SCRUM_HALF,
    "FH": Position.FLY_HALF,
    "CE": Position.INSIDE_CENTRE,
    "C": Position.INSIDE_CENTRE,
    "WG": Position.LEFT_WING,
    "W": Position.LEFT_WING,
    "FB": Position.FULLBACK,
}

def cached_page(title: str) -> Path:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_")
    return WIKI_CACHE_DIR / f"{slug}.txt"


def fetch_wikitext(title: str, use_cache: bool = True) -> Optional[str]:
    """Fetches a Wikipedia page's raw wikitext (main revision), disk-cached."""
    cache_file = cached_page(title)
    if use_cache and cache_file.exists():
        return cache_file.read_text(encoding="utf-8")

    params = {
        "action": "query", "titles": title, "format": "json",
        "prop": "revisions", "rvprop": "content", "rvslots": "main",
        "redirects": 1,
    }
    url = f"{WIKI_API}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    for attempt in range(5):
        try:
            with open_url(req, timeout=20) as resp:
                data = json.loads(resp.read())
            break
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 4:
                time.sleep(8 * (attempt + 1))
                continue
            logger.warning("could not fetch %r: %s", title, e)
            source_missing()
            return None
        except Exception as e:
            logger.warning("could not fetch %r: %s", title, e)
            source_missing()
            return None

    pages = data.get("query", {}).get("pages", {})
    page = next(iter(pages.values()), {})
    revisions = page.get("revisions")
    if not revisions:
        return None
    content = revisions[0]["slots"]["main"]["*"]
    write_atomic(cache_file, content.encode("utf-8"))
    time.sleep(2.5)  # politeness delay between live Wikipedia requests
    return content


def parse_current_squad(wikitext: str) -> List[dict]:
    """Everybody in the "Current squad" section of a national team's page, as
    `listed_player` gives them. Empty for a page without that section."""
    lines = _current_squad_section(wikitext).splitlines()
    return everybody_once(listed_player(line) for line in lines)


def _current_squad_section(wikitext: str) -> str:
    for heading in ("Current squad", "Squad=="):  # Germany's page has the short one
        start = wikitext.find(heading)
        if start != -1:
            section = wikitext[start + len(heading):]
            next_heading = re.search(r"\n==[^=]", section)
            return section[:next_heading.start()] if next_heading else section
    return ""


_SQUAD_LINE = re.compile(r"\{\{\s*nat rs player\s*\|(.*)", re.I)
# A field ends at the next "|" that isn't inside a link or a template.
_FIELD = re.compile(r"(\w+)\s*=((?:\[\[[^\]]*\]\]|\{\{(?:[^{}]|\{\{[^{}]*\}\})*\}\}|[^|{}\[\]])*)")


def listed_player(line: str) -> Optional[dict]:
    """{pos, name, caps, club} from a line `{{nat rs player|pos=...|name=...}}`
    (current squads, World Cup squads, Six Nations squads), None for any other
    line. The club is None where the page doesn't give it."""
    squad_line = _SQUAD_LINE.search(line)
    if not squad_line:
        return None
    fields = {key: value.strip() for key, value in _FIELD.findall(squad_line.group(1))}
    name = plain_name(fields.get("name", ""))
    if not name or not fields.get("pos"):
        return None
    caps = re.match(r"\d+", fields.get("caps", ""))
    return {"pos": fields["pos"], "name": name, "caps": int(caps.group()) if caps else 0,
            "club": clean_wiki_cell(fields.get("club", "")) or None}


def everybody_once(listed: Iterable[Optional[dict]]) -> List[dict]:
    """Some pages list a man once for every position he covers. The first,
    his main one, counts."""
    by_name: Dict[str, dict] = {}
    for player in listed:
        if player:
            by_name.setdefault(person_key(player["name"]), player)
    return list(by_name.values())


# code -> Wikipedia page title. Most unions follow "<Nation> national rugby
# union team"; a few need an explicit override (checked live - some redirect
# or use a different page structure and are better skipped than guessed at).
# Derived from `union_registry.UNION_REGISTRY` (the single source of truth
# for a union's Wikipedia squad-page title, among other things) - same
# contents as the hand-written dict this replaced.
WIKI_UNION_PAGES = {
    e.code: e.wiki_page_title for e in UNION_REGISTRY
    if e.wiki_page_title and e.needs_wiki_squad_fallback
}


@kept_on_disk
def build_wikipedia_pool(short_code: str, nation: str, season: str = "2026") -> List[Player]:
    """Scrapes `short_code`'s Wikipedia "Current squad" section and returns
    a `Player` per entry, compared with the internationals of `season`. Empty
    list if the page doesn't exist or doesn't have the expected template."""
    title = WIKI_UNION_PAGES.get(short_code)
    if not title:
        return []
    wikitext = fetch_wikitext(title)
    if not wikitext:
        return []
    peers = international_peers(season)
    strength = UNION_STRENGTH.get(short_code, DEFAULT_UNION_STRENGTH)

    pool: List[Player] = []
    for entry in parse_current_squad(wikitext):
        position = POS_CODE_MAP.get(entry["pos"])
        if position is None:
            continue
        name = entry["name"]
        rating = rate(name, position, nation=nation, caps=entry["caps"], peers=peers.get(position))
        pool.append(Player(
            name=name, nation=nation, natural_position=position, attributes=rating.in_union(strength),
            also_plays=with_unknown_twin(position)[1:], era="'26", caps=entry["caps"], club=entry["club"], data_source=rating.source,
            notes=f"2026 Wikipedia squad listing. {HOW_RATED[rating.source]}",
        ))
    return pool
