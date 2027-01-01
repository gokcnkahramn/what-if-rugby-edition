"""The matches somebody is watching, by id."""

from __future__ import annotations

import random
from typing import Dict, Iterable, Optional

from ..models.team import Team
from .before import Setup
from .session import GAMES, MatchSession, Refused
from .sheet import SIDES

ENGINES = tuple(GAMES)
# The latest ones. Nobody goes back to a match that long ago.
KEPT = 12

SESSIONS: Dict[str, MatchSession] = {}


def create_session(engine: str, home: Team, away: Team, *, seed: Optional[int] = None, match_id: Optional[str] = None,
                   managed_sides: Iterable[str] = (), tactics: Optional[Dict[str, dict]] = None, **setup) -> MatchSession:
    """A match that waits for kick-off. `match_id` if it had one before, the rest as in `Setup`."""
    for team in (home, away):
        problems = team.lineup.validate()
        if problems:
            raise Refused(f"{team.name}: {' '.join(problems)}")
    match = MatchSession(engine, Setup(
        home, away, random.randrange(2**31) if seed is None else seed,
        managed_sides=tuple(side for side in SIDES if side in managed_sides), tactics=tactics or {}, **setup,
    ), match_id)
    keep(match)
    return match


def keep(match: MatchSession) -> None:
    """Puts it (back) among the latest ones."""
    SESSIONS.pop(match.id, None)
    SESSIONS[match.id] = match
    while len(SESSIONS) > KEPT:
        del SESSIONS[next(iter(SESSIONS))]
