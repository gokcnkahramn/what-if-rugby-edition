"""What goes on over several seasons, for the browser."""

from __future__ import annotations

from .career.history import PastSeason, look_back
from .career.seasons import why_it_ends
from .tournament.season import SeasonSession


def career_json(session: SeasonSession) -> dict:
    """`end`: how this season ended, None before it is over. `over` in it says why there is no
    next one."""
    career = session.career
    past = look_back(session) if session.finished else None
    return {
        "budget": career.budget, "past": [_past_json(season) for season in career.past],
        "end": past and {**_past_json(past), "over": why_it_ends(session, past)},
    }


def _past_json(season: PastSeason) -> dict:
    return {**season._asdict(), "competitions": [one._asdict() for one in season.competitions], "verdict": season.verdict._asdict()}
