"""What a manager looks at first: his matches and his messages, for the browser."""

from __future__ import annotations

from typing import List, Optional

from .career.board import where_it_stands
from .career.inbox import inbox
from .competition_json import match_json, so_far
from .tournament.season import SeasonPart, SeasonSession, known_matches
from .webapp_state import _register_match


def calendar_json(session: SeasonSession) -> List[dict]:
    """Every match of the user's team that has been played or is known to come, by day. `match`
    leads to the report, `score` is None before it has been played."""
    me = session.my_team
    parts = [(part.block, part.results, part.tournament.to_come) for part in session.parts]
    rows = [
        {"name": block.display_name, "code": block.code, "date": one.date, **fixture}
        for block, results, to_come in parts or [(block, [], known_matches(block, session.year)) for block in session.blocks if me in block.team_names]
        for one, fixture in [*((one, match_json(one)) for one in results if me in (one.home.name, one.away.name)),
                             *((one, _not_played(one)) for one in to_come if me in (one.home, one.away))]
    ]
    return sorted(rows, key=lambda row: row["date"] or "")


def _not_played(match) -> dict:
    return {"match": None, "stage": "", "home": match.home, "away": match.away, "score": None, "winner": None}


def inbox_json(session: SeasonSession) -> List[dict]:
    return [{**message._asdict(), "match": message.match and _register_match(message.match)} for message in inbox(session)]


def board_json(session: SeasonSession) -> Optional[dict]:
    """What the board wants, and how it looks now. None in games from before there was one."""
    career = session.career
    if career.goal is None:
        return None
    part = next((part for part in session.parts if part.block.key == career.goal.competition), None)
    return {"goal": career.goal.words, "code": part.block.code if part else None, "confidence": career.confidence,
            "now": where_it_stands(career.goal, _report(part), session.my_team) if part and part.results else ""}


def _report(part: SeasonPart):
    return part.report or so_far(part.tournament, part.results)
