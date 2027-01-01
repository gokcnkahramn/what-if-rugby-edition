"""Real squads for international invitational/composite sides that are NOT
World Rugby unions (so never appear in rugbydata, no per-union caps concept)
but genuinely do play full test matches against national teams - the
British & Irish Lions and the discontinued Pacific Islanders. Same honesty
convention as `wikipedia_squad.py`'s Barbarians-adjacent pools: a real
name's attributes come from rugbydata's global player registry when that
name resolves there, a documented generic position archetype otherwise -
never invented. The two real Wikipedia pages involved use genuinely
different wikitext table shapes from `parse_current_squad`'s
`{{nat rs player}}` assumption, so each gets its own small parser here
rather than forcing them through that one.
"""

from __future__ import annotations

import re
from typing import List, Optional

from ...models.player import Player
from ...models.position import Position
from .kept_on_disk import kept_on_disk
from .known_players import HOW_RATED, rate
from .person_names import plain_name
from .position_mapping import with_unknown_twin
from .union_registry import NATION_DISPLAY
from .wiki_table_utils import split_wiki_row_cells, table_rows
from .wikipedia_squad import POS_CODE_MAP, fetch_wikitext

# -- British & Irish Lions -----------------------------------------------
# The real, current tour squad's Wikipedia page title. Unlike a permanent
# union, the Lions don't have a single "current squad" page - each real
# tour gets its own article, re-announced every ~4 years - so this is
# pinned to the latest real tour rather than derived from a pattern.
LIONS_TOUR_PAGE_TITLE = "2025 British & Irish Lions tour to Australia"

_LIONS_POSITION_WORDS = {
    "hooker": Position.HOOKER,
    "prop": Position.LOOSEHEAD_PROP,
    "second row": Position.LOCK_1,
    "second-row": Position.LOCK_1,
    "lock": Position.LOCK_1,
    # "Back row" (used by this table for both flanker and number 8 alike)
    # is genuinely ambiguous in this real wikitext - same single-slot
    # limitation `wikipedia_squad.POS_CODE_MAP`'s own "FL"/"BR" mapping
    # already documents, draft into either freely.
    "back row": Position.BLINDSIDE_FLANKER,
    "flanker": Position.BLINDSIDE_FLANKER,
    "number 8": Position.NUMBER_8,
    "number eight": Position.NUMBER_8,
    "scrum-half": Position.SCRUM_HALF,
    "scrum half": Position.SCRUM_HALF,
    "fly-half": Position.FLY_HALF,
    "fly half": Position.FLY_HALF,
    "centre": Position.INSIDE_CENTRE,
    "wing": Position.LEFT_WING,
    "full-back": Position.FULLBACK,
    "full back": Position.FULLBACK,
    "fullback": Position.FULLBACK,
}


def _lions_position_from_text(text: str) -> Optional[Position]:
    low = text.lower().strip()
    for key, pos in _LIONS_POSITION_WORDS.items():
        if key in low:
            return pos
    return None


def parse_lions_tour_squad(wikitext: str) -> List[dict]:
    """[{name, position, nation, caps}] from the table of the squad on the page of a tour.
    `nation` is a code like "IRE", `caps` those for his country and not for the Lions, None if
    it isn't there."""
    _before, _heading, below = wikitext.partition("British & Irish Lions===")
    start = below.find("{|")
    end = below.find("|}", start)
    if start == -1 or end == -1:
        return []
    columns, rows = table_rows(below[start:end].splitlines())
    players = [_lions_player(row, columns[1:]) for row in rows]
    return [player for player in players if player]


def _lions_player(row: List[str], columns: List[str]) -> Optional[dict]:
    """`columns` without the name. It is read by itself: `{{sortname|First|Last}}` has two parts,
    and of those `clean_wiki_cell` keeps the last."""
    name, _bar, rest = "\n".join(row).strip().lstrip("|").partition("||")
    cells = dict(zip(columns, split_wiki_row_cells([rest])))
    position = _lions_position_from_text(cells.get("Position", ""))
    if "{{sortname" not in name or position is None:
        return None
    caps = re.match(r"\s*(\d+)", next((cells[one] for one in columns if "caps" in one.lower() and one in cells), ""))
    return {"name": plain_name(name), "position": position, "nation": cells.get("National team", "").strip(),
            "caps": int(caps.group(1)) if caps else None}


@kept_on_disk
def build_lions_pool() -> List[Player]:
    """Real 2025 British & Irish Lions tour squad (Australia), scraped from
    its own Wikipedia tour-squad table - no manual entry needed, unlike the
    Barbarians' hand-typed list, since this page's table is clean and
    regular. Every one of these names is a current Tier 1 international, so
    almost all resolve to a real rugbydata career-stats cross-reference; no
    union-strength scaling is applied (unlike a normal union pool) since the
    Lions aren't one real union with one real strength level - they're a
    hand-picked composite of the 4 home unions' own best players, each
    already correctly rated by their individual cross-referenced stats."""
    wikitext = fetch_wikitext(LIONS_TOUR_PAGE_TITLE)
    if not wikitext:
        return []
    entries = parse_lions_tour_squad(wikitext)

    pool: List[Player] = []
    for entry in entries:
        position = entry["position"]
        full_name = entry["name"]
        rating = rate(full_name, position, caps=entry.get("caps"))
        note = f"2025 British & Irish Lions tour squad (Australia). {HOW_RATED[rating.source]}"
        pool.append(Player(
            full_name, NATION_DISPLAY.get(entry["nation"], entry["nation"] or "Unknown"),
            position, rating.attributes, era="'25", notes=note, data_source=rating.source, also_plays=with_unknown_twin(position)[1:],
            caps=entry.get("caps"),
        ))
    return pool


# -- Pacific Islanders (2004-2008, discontinued) --------------------------
# Not in rugbydata (confirmed by scanning the dataset), and no longer an
# active side (the Pacific Islands Rugby Alliance folded in 2009) - the
# only real squad to scrape is its last real tour, 2008.
PACIFIC_ISLANDERS_PAGE_TITLE = "Pacific Islanders rugby union team"


def parse_pacific_islanders_squad(wikitext: str) -> List[dict]:
    """Parses the real `{{rugby squad player|pos=...|name={{flagicon|NAT}}
    [[Name]]|...}}` lines under `==Squad==` on the Pacific Islanders'
    Wikipedia page (the 2008 tour squad - its last real one) - a third,
    genuinely different real template from both `{{nat rs player}}` and the
    Lions' plain wikitable, so reuses `wikipedia_squad.POS_CODE_MAP`'s
    jersey-code mapping but its own name/nation extraction. Returns
    `[{name, position, nation_code}]`."""
    start = wikitext.find("==Squad==")
    if start == -1:
        return []
    heading_match = re.search(r"\n==[^=]", wikitext[start + 9:])
    end = start + 9 + heading_match.start() if heading_match else len(wikitext)
    section = wikitext[start:end]

    entries: List[dict] = []
    for line in section.splitlines():
        if "rugby squad player" not in line:
            continue
        pos_m = re.search(r"\|\s*pos\s*=\s*(\w+)", line)
        if not pos_m:
            continue
        position = POS_CODE_MAP.get(pos_m.group(1))
        if position is None:
            continue
        name_field_m = re.search(r"name\s*=\s*(.*?)\s*\|(?:other|club)", line)
        name_field = name_field_m.group(1) if name_field_m else line
        nat_m = re.search(r"flagicon\|([A-Za-z]+)", name_field)
        name_m = re.search(r"\[\[[^\]]+\]\]", name_field)
        if not name_m:
            continue
        entries.append({
            "name": plain_name(name_m.group()),
            "position": position,
            "nation_code": nat_m.group(1) if nat_m else None,
        })
    return entries


@kept_on_disk
def build_pacific_islanders_pool() -> List[Player]:
    """Real 2008 Pacific Islanders tour-to-Europe squad (its last real
    season before the alliance folded) - a genuine historical composite
    side (Fiji/Samoa/Tonga), never a World Rugby union. No real caps field
    on this template."""
    wikitext = fetch_wikitext(PACIFIC_ISLANDERS_PAGE_TITLE)
    if not wikitext:
        return []
    entries = parse_pacific_islanders_squad(wikitext)

    pool: List[Player] = []
    for entry in entries:
        position = entry["position"]
        full_name = entry["name"]
        nation_code = entry.get("nation_code")
        nation_for_lookup = NATION_DISPLAY.get(nation_code, nation_code or None)
        rating = rate(full_name, position, nation=nation_for_lookup, year=2008)
        note = f"2008 Pacific Islanders tour squad, their last before the alliance folded. {HOW_RATED[rating.source]}"
        pool.append(Player(
            full_name, NATION_DISPLAY.get(nation_code, nation_code or "Unknown"),
            position, rating.attributes, era="'08", notes=note, data_source=rating.source, also_plays=with_unknown_twin(position)[1:],
        ))
    return pool
