"""One game over several seasons: what its manager takes along from each to the next."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Dict, List, NamedTuple, Optional

from .board import FIRST_CONFIDENCE, Goal
from .history import PastSeason
from .market import Window


class News(NamedTuple):
    """Something that happened in the summer before a season."""

    title: str
    words: str
    club: Optional[str] = None  # whose crest goes with it


@dataclass
class Career:
    """It is saved with the season it has got to."""

    # Two games with the same club don't go the same way.
    luck: int = field(default_factory=lambda: random.randrange(10 ** 6))
    budget: int = 0  # what is left of the money for transfers
    confidence: int = FIRST_CONFIDENCE  # of the board, 0 to 100
    goal: Optional[Goal] = None  # of this season
    past: List[PastSeason] = field(default_factory=list)
    # By `Player.key`, to which club somebody has gone in this game, see `whereabouts.py`.
    moved: Dict[str, str] = field(default_factory=dict)
    # Club -> who has its place in the fixture lists since somebody went up or down.
    places: Dict[str, str] = field(default_factory=dict)
    # Points in the world ranking when the season began, of whoever has other ones than really.
    ranking: Dict[str, float] = field(default_factory=dict)
    window: Optional[Window] = None  # while it is open
    news: List[News] = field(default_factory=list)
