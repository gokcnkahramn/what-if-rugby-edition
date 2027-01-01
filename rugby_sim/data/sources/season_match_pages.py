"""Reads the Wikipedia page of a whole season of the Six Nations, the Five Nations, the Tri Nations
or the Rugby Championship: every match with its date, score and both line-ups.

A match is a `{{Rugbybox|...}}` with two tables below it, a row for every shirt: position code,
number, name. The pages of the Tri Nations have them from the first year on (1996), those of the
Six Nations since 2000. Whether a year has them is only known once it has been read.

Who these players are and how good they were is the business of `historical_six_nations.py`,
`historical_rugby_championship.py` and `data/classics/squads.py`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from ...models.position import Position
from .person_names import plain_name
from .position_mapping import CENTRES, FLANKERS, LOCKS, PROPS, WINGS, Positions

# The position codes of the match line-up tables, the same for both
# competitions (checked for 1996-2024).
MATCH_POSITIONS: Dict[str, Positions] = {
    "FB": (Position.FULLBACK,), "RW": (Position.RIGHT_WING,), "OC": (Position.OUTSIDE_CENTRE,),
    "IC": (Position.INSIDE_CENTRE,), "LW": (Position.LEFT_WING,), "FH": (Position.FLY_HALF,),
    "SH": (Position.SCRUM_HALF,), "N8": (Position.NUMBER_8,), "OF": (Position.OPENSIDE_FLANKER,),
    "BF": (Position.BLINDSIDE_FLANKER,), "RL": (Position.LOCK_2,), "LL": (Position.LOCK_1,),
    "TP": (Position.TIGHTHEAD_PROP,), "HK": (Position.HOOKER,), "LP": (Position.LOOSEHEAD_PROP,),
    # Replacements often only have a code for the kind of position.
    "PR": PROPS, "LK": LOCKS, "FL": FLANKERS, "CE": CENTRES, "C": CENTRES, "WG": WINGS, "W": WINGS,
}


@dataclass
class SeasonMatchLineupEntry:
    position_code: str
    name: str


@dataclass
class SeasonMatch:
    date: str
    home_code: str
    away_code: str
    home_score: Optional[int]
    away_score: Optional[int]
    home_lineup: List[SeasonMatchLineupEntry] = field(default_factory=list)
    away_lineup: List[SeasonMatchLineupEntry] = field(default_factory=list)


_TEAM_CODE_RE = re.compile(r"\{\{Ru(?:-rt)?\|([A-Za-z]{2,3})(?:\|[^}]*)?\}\}", re.IGNORECASE)
_SCORE_RE = re.compile(r"[–−\-]")  # en dash / minus sign / hyphen, whichever the page used
_LINEUP_ROW_RE = re.compile(r"^\|\s*([A-Za-z0-9]{1,3})\s*\|\|\s*'''?\s*\d+\s*'''?\s*\|\|\s*(.+?)\s*$")
_INNER_TABLE_START_RE = re.compile(r'\{\|[^\n{}]*cellspacing\s*=\s*"0"', re.IGNORECASE)


def _find_matching_close(text: str, open_pos: int) -> int:
    """Returns the index right after the `}}` that closes the `{{` opening
    at `open_pos`, tracking nesting depth - a naive first-`}}` search cuts
    the block off inside a NESTED template (e.g. `{{Ru-rt|RSA}}` inside
    `{{Rugbybox|home={{Ru-rt|RSA}}|...}}`), which is exactly what a real
    Rugbybox block always contains."""
    depth = 0
    i = open_pos
    n = len(text)
    while i < n - 1:
        two = text[i:i + 2]
        if two == "{{":
            depth += 1
            i += 2
            continue
        if two == "}}":
            depth -= 1
            i += 2
            if depth == 0:
                return i
            continue
        i += 1
    return n


def _parse_rugbybox_fields(block: str) -> dict:
    fields: Dict[str, str] = {}
    for m in re.finditer(r"\|\s*(\w+)\s*=\s*(.*)", block):
        key, value = m.group(1), m.group(2).strip()
        if key not in fields:  # first occurrence wins (home/away are unique keys)
            fields[key] = value
    return fields


def _parse_lineup_lines(lines: List[str]) -> List[SeasonMatchLineupEntry]:
    entries = []
    for line in lines:
        m = _LINEUP_ROW_RE.match(line.strip())
        if not m:
            continue
        code, name = m.group(1), plain_name(m.group(2))
        if name:
            entries.append(SeasonMatchLineupEntry(code.upper(), name))
    return entries


def parse_season_matches(wikitext: str) -> List[SeasonMatch]:
    """Every match on the page of a season, in its order, which is that of the calendar. A match
    is a `{{Rugbybox|...}}`, and all up to the next one belongs to it. Both line-ups are empty if
    the page has none, as in the first years."""
    starts = [box.start() for box in re.finditer(r"\{\{\s*[Rr]ugbybox", wikitext)]
    matches = [_read_match(wikitext[start:end]) for start, end in zip(starts, [*starts[1:], len(wikitext)])]
    return [match for match in matches if match]


def _read_match(text: str) -> Optional[SeasonMatch]:
    """None if it isn't a match between two countries."""
    end = _find_matching_close(text, 0)
    fields = _parse_rugbybox_fields(text[:end])
    # Some of the first pages (1996) say "team1" and "team2".
    home = _TEAM_CODE_RE.search(fields.get("home") or fields.get("team1", ""))
    away = _TEAM_CODE_RE.search(fields.get("away") or fields.get("team2", ""))
    if not home or not away:
        return None
    home_score, away_score = _read_score(fields.get("score", ""))
    home_lineup, away_lineup = _read_lineups(text[end:])
    return SeasonMatch(
        date=fields.get("date", ""), home_code=home.group(1).upper(), away_code=away.group(1).upper(),
        home_score=home_score, away_score=away_score, home_lineup=home_lineup, away_lineup=away_lineup,
    )


def _read_score(text: str) -> Tuple[Optional[int], Optional[int]]:
    home, *away = _SCORE_RE.split(text, maxsplit=1)
    try:
        return int(home.strip()), int(re.sub(r"\D.*$", "", away[0].strip()))
    except (IndexError, ValueError):
        return None, None


def _read_lineups(text: str) -> Tuple[List[SeasonMatchLineupEntry], List[SeasonMatchLineupEntry]]:
    """They are two tables side by side, home and away."""
    starts = [table.start() for table in _INNER_TABLE_START_RE.finditer(text)]
    if len(starts) < 2:
        return [], []
    end = starts[2] if len(starts) > 2 else None
    return _parse_lineup_lines(text[starts[0]:starts[1]].splitlines()), _parse_lineup_lines(text[starts[1]:end].splitlines())
