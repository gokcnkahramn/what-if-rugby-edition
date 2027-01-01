"""The commentary of a match, one event per line."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class CommentaryEvent:
    minute: int
    team: str  # the side it is about, "" for both
    text: str
    score_home: int
    score_away: int
    # What happened, one of the kinds of `phrases.py`. The browser goes by
    # this and never by the words. "" in a match saved before 2027.
    kind: str = ""
    player: Optional[str] = None  # of `team`
    # When exactly, in seconds that were played. Only the Spatial Engine knows it.
    second: Optional[float] = None
    # Where the ball was (`old/territory.py`): "home_22", "midfield", ... and
    # "left", "middle" or "right".
    zone: Optional[str] = None
    side: Optional[str] = None

    def __str__(self) -> str:
        return f"[{self.minute:>2}'] {self.text}  ({self.score_home}-{self.score_away})"
