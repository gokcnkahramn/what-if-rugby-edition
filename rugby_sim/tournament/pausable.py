"""A competition that runs on its own thread and stops whenever the user has
something to do.

Tournament mode and Season mode play every fixture between other teams on a
background thread. When the user's own match (or transfer window) comes up,
that thread calls `stop_for_user` and sleeps. The web request that started
the competition gets control back at that moment, and a later request wakes
the thread again with `continue_to_next_stop`.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Callable, Dict, List, Optional

from ..engine.results import MatchResult
from .team_sheet import TeamSheet

if TYPE_CHECKING:
    from ..match_sessions import MatchSession
    from .competitions import AnyTournament

logger = logging.getLogger(__name__)


@dataclass(kw_only=True)
class PausableSession:
    # "running" | "paused" (the user's match is on) | "transfer_window" | "finished" | "error",
    # and "summer" while a season hasn't begun
    status: str = "running"
    error: Optional[str] = None
    save_id: Optional[str] = None  # None if it isn't saved

    # What the user decides. Everything about their last match is what the next
    # one starts with. Every fixture between other teams is played on the Old
    # Engine.
    my_team: Optional[str] = None
    engine: str = "old"
    tactics: Optional[Dict[str, str]] = None
    favored_player: Optional[str] = None
    sheet: TeamSheet = field(default_factory=TeamSheet)

    # The competition being played now, None before the first one has begun.
    tournament: Optional[AnyTournament] = None
    all_results: List[MatchResult] = field(default_factory=list)  # in the order they were played
    # The user's fixture that is on right now, see `fixture_pause.py`.
    match: Optional[MatchSession] = None

    # Guards `status`, the one thing both threads act on.
    _status_changed: threading.Condition = field(default_factory=threading.Condition, repr=False)

    @property
    def matches_of_mine(self) -> int:
        """How many the user's team has played."""
        return sum(self.my_team in (result.home.name, result.away.name) for result in self.all_results)

    def start(self, work: Callable[[], None]) -> None:
        """Runs `work` on a background thread and returns once it has stopped
        for the user or ended."""
        self.status = "running"
        threading.Thread(target=self._run, args=(work,), daemon=True).start()
        self.wait_while_running()

    def stop_for_user(self, status: str) -> None:
        """Called by `work` itself: hands control to the user and sleeps
        until `continue_to_next_stop`."""
        with self._status_changed:
            self._set_status(status)
            self._status_changed.wait_for(lambda: self.status == "running")

    def continue_to_next_stop(self) -> None:
        """Called by a web request: wakes `work` and returns once it has
        stopped for the user again or ended."""
        with self._status_changed:
            self._set_status("running")
        self.wait_while_running()

    def wait_while_running(self) -> None:
        with self._status_changed:
            self._status_changed.wait_for(lambda: self.status != "running")

    def _set_status(self, status: str) -> None:
        self.status = status
        self._status_changed.notify_all()

    def _run(self, work: Callable[[], None]) -> None:
        """Whatever goes wrong in `work` ends as status "error", so a request
        waiting for it always gets an answer."""
        try:
            work()
        except ValueError as e:
            self.error = str(e)
        except Exception as e:
            logger.exception("[pausable] competition stopped by an unexpected error")
            self.error = f"unexpected error: {e}"
        with self._status_changed:
            self._set_status("error" if self.error else "finished")
