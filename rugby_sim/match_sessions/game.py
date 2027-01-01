"""What every engine has to give and to take, so that a match looks the same on both."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from ..engine.commentary import CommentaryEvent
from ..engine.results import MatchResult, TeamMatchStats
from ..engine.rules.replacements import PlannedChange
from ..models.player import Player
from ..models.position import Position
from .sheet import Sheet


class Penalty(NamedTuple):
    """The manager of `side` has to decide what to do with it."""

    side: str
    can_go_for_posts: bool
    where: str


class Moment(NamedTuple):
    """How far a match has been played, and how it stands there."""

    steps: int
    standing: tuple


class Game(ABC):
    """A match as somebody sees it who watches it. The engine may be ahead of that:
    whatever this tells is about the moment that is shown."""

    #: Whether rain and wind change anything on this engine.
    knows_weather = False
    #: How far it has been played, in steps of its own size.
    steps = 0

    # What the manager asks for has to be possible as far as the sheet says. False
    # from one of these means: the match was faster, it isn't possible any more.

    @abstractmethod
    def substitute(self, side: str, position: Position, player: Player) -> bool: ...

    @abstractmethod
    def swap(self, side: str, one: Position, other: Position) -> bool: ...

    @abstractmethod
    def set_tactics(self, side: str, choices: dict) -> None: ...

    @abstractmethod
    def set_plan(self, side: str, changes: List[PlannedChange]) -> None: ...

    @abstractmethod
    def decide_penalty(self, choice: str) -> None: ...

    @abstractmethod
    def leave_to_the_assistant(self) -> None:
        """Nobody manages a side any more."""

    @abstractmethod
    def show_more(self, moments_only: bool) -> float:
        """Shows the next bit. Returns how many seconds that takes to watch."""

    @abstractmethod
    def rush(self) -> None:
        """Plays a good bit of the match for nobody to see."""

    @abstractmethod
    def _step(self) -> object:
        """The smallest bit there is. Counts it in `steps`."""

    def play_to(self, steps: int) -> None:
        """Plays on, for nobody to see, up to where somebody has been before."""
        while self.steps < steps and not (self.finished or self.pending_penalty):
            self._step()

    @property
    def moment(self) -> Moment:
        return Moment(self.steps, self._standing())

    @abstractmethod
    def _standing(self) -> tuple:
        """Two matches that agree in this are the same one. It is about what the engine has
        played, whether it has been shown or not."""

    @property
    @abstractmethod
    def told(self) -> Sequence[CommentaryEvent]:
        """The commentary so far."""

    @property
    @abstractmethod
    def clock_seconds(self) -> float: ...

    @property
    @abstractmethod
    def minute(self) -> int: ...

    @property
    @abstractmethod
    def score(self) -> Tuple[int, int]: ...

    @property
    @abstractmethod
    def finished(self) -> bool: ...

    @property
    @abstractmethod
    def pending_penalty(self) -> Optional[Penalty]: ...

    @property
    @abstractmethod
    def shootout_winner(self) -> Optional[str]:
        """The side that has won the kicking competition, if it came to that."""

    @abstractmethod
    def sheet(self, side: str) -> Sheet: ...

    @abstractmethod
    def stats(self) -> Dict[str, TeamMatchStats]:
        """By side."""

    @abstractmethod
    def picture(self) -> Optional[dict]:
        """Where everybody is, for an engine that knows it."""

    @abstractmethod
    def result(self) -> MatchResult:
        """Of a finished match."""
