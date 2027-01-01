"""A match that somebody watches and manages, the same for every mode and for both
engines.

`session.MatchSession` is the match with its clock and everything a manager can do.
What he does before kick-off is in `before.py`, and from kick-off on one of the two
engines plays: `old_game.py`, `spatial_game.py`.
"""

from .registry import ENGINES, SESSIONS, create_session, keep
from .session import SPEEDS, VIEWS, MatchSession, Refused

__all__ = ["ENGINES", "SESSIONS", "SPEEDS", "VIEWS", "MatchSession", "Refused", "create_session", "keep"]
