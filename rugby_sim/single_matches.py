"""A match that belongs to no competition and no cup. It is a saved game of its own, from the
first decision of its manager until he has read the report."""

from __future__ import annotations

from functools import partial
from typing import Optional

from .kept_match import keep, next_match
from .match_sessions import SESSIONS, MatchSession, create_session
from .models import Team
from .open_games import OpenGames
from .saves import delete_save, is_saved, new_save_id, read_save, write_save
from .webapp_state import _register


def begin(page: dict, engine: str, seed: Optional[int], home: Team, away: Team, **setup) -> MatchSession:
    """`page`: how the browser shows it, which comes back with the list of the saves. `setup`:
    as in `create_session`."""
    match = create_session(engine, home, away, seed=seed, match_id=new_save_id(), **setup)

    def save(match: MatchSession) -> None:
        if not is_saved(match.id):
            summary = {"mode": "match", "title": f"{home.name} v {away.name}", "page": page, "results": 0}
            write_save(match.id, summary, {"home": home, "away": away, **setup})
        keep(match.id, 0, match)

    match.on_save = save
    return match


def has_been_read(match: MatchSession) -> None:
    """Its report. A match of a competition has no save of its own, and nothing happens."""
    if is_saved(match.id):
        match.is_done_with()
        delete_save(match.id)


def _from_save(save_id: str) -> MatchSession:
    about = read_save(save_id)
    for side in ("home", "away"):
        _register(about[side].lineup.matchday_squad())
    return next_match(save_id, 0, partial(create_session, **about), engine="old", match_id=save_id)


SINGLE_MATCHES = OpenGames("match", _from_save, SESSIONS, match_of=lambda match: match)
