"""The 2027 Six Nations Championship - real fixture list recovered from
Wikipedia, used as a `real_fixtures.load_real_fixtures` fallback.

Why this exists at all: this is a future real season (kicks off 5 Feb 2027 -
in the future as far as any data source is concerned), so there is no
`rugbydata` fixture list to replay the way `real_fixtures.py` recovers past
Six Nations seasons - `fetch_season_fixture_index("2027")` can never recover
these matches the normal way.

What IS available: the real, already-published 2027 fixture list (dates,
kickoff times, venues, home/away pairings for all 5 rounds) is already up on
Wikipedia - same situation `world_cup_2027.py` handles for the real pool
draw, and `nations_championship_2026.py` handles for the 2026 Nations
Championship. Confirmed live against
https://en.wikipedia.org/wiki/2027_Six_Nations_Championship on 2026-12-12:
the page's `==Fixtures==` section holds 5 rounds of 3 `{{rugbybox ...}}`
templates each (15 matches total), every one of them still unplayed (every
`|score =` field is empty) - a real, firmly-scheduled fixture list with known
opponents/dates/venues but no real result yet (same convention
`world_cup_2027.py`/`nations_championship_2026.py` already use: a real
fixture replays with OUR engine regardless of whether the real match has
already happened).

This is scoped to EXACTLY this one competition/season. Once rugbydata picks
up 2027 fixtures (or real results start landing on the live page and this
module should start returning them instead of leaving them to our own
engine), re-check this module against the live page before trusting it
further - do not guess ahead of the source.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional

from .wikipedia_squad import fetch_wikitext

PAGE_TITLE = "2027 Six Nations Championship"

# Wikipedia's `{{ru-rt|...}}`/`{{ru|...}}` three-letter codes -> the same
# full nation display names used everywhere else in this project (matches
# `real_fixtures.TOURNAMENTS["six_nations"].teams` exactly).
CODE_TO_NATION = {
    "ENG": "England", "FRA": "France", "IRE": "Ireland",
    "SCO": "Scotland", "WAL": "Wales", "ITA": "Italy",
}

_MONTH_NUM = {
    "January": "01", "February": "02", "March": "03", "April": "04",
    "May": "05", "June": "06", "July": "07", "August": "08",
    "September": "09", "October": "10", "November": "11", "December": "12",
}

_ROUND_HEADING_RE = re.compile(r"^===\s*Round\s+(\d+)\s*===\s*$")
_REGUBYBOX_START_RE = re.compile(r"\{\{\s*rugbybox")
_DATE_RE = re.compile(r"\|\s*date\s*=\s*(\d{1,2} \w+ 2027)")
_TEAM1_RE = re.compile(r"\|\s*team1\s*=\s*\{\{ru-rt\|(\w+)\}\}")
_TEAM2_RE = re.compile(r"\|\s*team2\s*=\s*\{\{ru\|(\w+)\}\}")
# `\s*` between "=" and the captured value would also swallow the newline
# after an empty "|score = " line and keep matching into the NEXT line's
# content (confirmed live: it captured "|report = " as if it were the score)
# - restrict the gap to same-line whitespace only.
_SCORE_RE = re.compile(r"\|[ \t]*score[ \t]*=[ \t]*(.*)")


@dataclass
class SNFixture:
    round_no: int
    date: str  # YYYYMMDD
    home: str
    away: str
    played: bool  # False for a scheduled-but-not-yet-played match


def _parse_wiki_date(raw: str) -> Optional[str]:
    """"5 February 2027" -> "20270205"."""
    parts = raw.strip().split()
    if len(parts) != 3:
        return None
    day, month_name, year = parts
    month = _MONTH_NUM.get(month_name)
    if month is None:
        return None
    return f"{year}{month}{int(day):02d}"


def parse_fixtures(wikitext: str) -> List[SNFixture]:
    """Walks the `===Round N===` subsections under `==Fixtures==`, parsing
    each `{{rugbybox ...}}` match template regardless of whether it carries a
    real score yet."""
    fixtures: List[SNFixture] = []
    current_round: Optional[int] = None
    lines = wikitext.splitlines()
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        m_round = _ROUND_HEADING_RE.match(stripped)
        if m_round:
            current_round = int(m_round.group(1))
            i += 1
            continue

        if current_round is not None and _REGUBYBOX_START_RE.search(stripped):
            block_lines = []
            while i < len(lines):
                block_lines.append(lines[i])
                # Not just "any '}}' substring" - a parameter line like
                # `|team1 = {{ru-rt|IRE}}` contains one too, which cut the
                # block short before `team2` (confirmed live). Only the
                # template's own closing line is a bare "}}".
                if lines[i].strip() == "}}":
                    break
                i += 1
            block = "\n".join(block_lines)

            m_date = _DATE_RE.search(block)
            m_team1 = _TEAM1_RE.search(block)
            m_team2 = _TEAM2_RE.search(block)
            m_score = _SCORE_RE.search(block)
            date = _parse_wiki_date(m_date.group(1)) if m_date else None
            home = CODE_TO_NATION.get(m_team1.group(1)) if m_team1 else None
            away = CODE_TO_NATION.get(m_team2.group(1)) if m_team2 else None
            if date and home and away:
                played = bool(m_score and m_score.group(1).strip())
                fixtures.append(SNFixture(
                    round_no=current_round, date=date, home=home, away=away, played=played,
                ))
        i += 1

    return fixtures


def fetch_six_nations_2027_fixtures(use_cache: bool = True) -> List[SNFixture]:
    wikitext = fetch_wikitext(PAGE_TITLE, use_cache=use_cache)
    if not wikitext:
        return []
    return parse_fixtures(wikitext)
