"""The match somebody is in the middle of, as a part of his saved game.

Every game that has matches asks `next_match` for the one that comes next. It is the one that
was left, if there is one, and from its first decision on it is saved with the game.
"""

from __future__ import annotations

import logging
from typing import Callable, Dict, Optional

from .match_sessions import SESSIONS, MatchSession
from .match_sessions.record import bring_back, record_of
from .match_sessions.sheet import SIDES
from .open_games import GameIsGone, open_the_game_with
from .saves import read_match, write_match

logger = logging.getLogger(__name__)


def next_match(save_id: Optional[str], results: int, new_match: Callable[..., MatchSession], **how) -> MatchSession:
    """`results`: how many matches the game has had before. `new_match(engine=, seed=)` makes the
    match as it is at first, `how` has the two for one that hasn't begun. Without a `save_id`
    it isn't saved."""
    left = read_match(save_id, results) if save_id else None
    match = bring_back(left, new_match) if left else new_match(**how)
    if save_id:
        match.on_save = lambda match: keep(save_id, results, match)
    return match


def find_match(match_id: str) -> MatchSession:
    """Somebody may still have it on his screen although its game was closed in the meantime."""
    if match_id not in SESSIONS:
        open_the_game_with(match_id)
    if match_id not in SESSIONS:
        raise GameIsGone("This match is gone, start a new one.")
    return SESSIONS[match_id]


def who_plays(match: MatchSession) -> Dict[str, dict]:
    """For the summary of a save, by side."""
    return {side: {"name": match.setup.team(side).name, "short_code": match.setup.team(side).short_code} for side in SIDES}


def keep(save_id: str, results: int, match: MatchSession) -> None:
    summary = {
        "id": match.id, "engine": match.engine, "kicked_off": match.kicked_off, "finished": match.finished,
        "minute": match.minute, "score": list(match.score), **who_plays(match),
    }
    try:
        write_match(save_id, results, summary, record_of(match))
    except OSError as e:  # a full disk is no reason to stop the match
        logger.warning("[saves] could not save the match: %s", e)
