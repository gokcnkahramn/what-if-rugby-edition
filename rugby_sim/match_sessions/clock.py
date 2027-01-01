"""The clock of a match that somebody watches.

The server moves it, by real time and the speed that was chosen. Browsers only look,
so a slow one, a second window or a reload never change how fast a match goes. While
nobody looks the match waits, and it goes on with the next look.
"""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from .session import MatchSession

WAKE_UP_EVERY_S = 0.05
WAITS_WITHOUT_A_LOOK_FOR_S = 10.0
# The match is let go after so many steps, so a click never waits long for its turn.
MOST_AT_ONCE = 60
# More than that is never lost if the game is closed in the middle of a match.
SAVES_EVERY_S = 5.0


class Clock:
    def __init__(self, match: MatchSession):
        self._match = match
        self._last_look = 0.0
        self._thread: Optional[threading.Thread] = None

    def somebody_looks(self) -> None:
        self._last_look = time.monotonic()
        with self._match.lock:
            if not self._match.finished and not (self._thread and self._thread.is_alive()):
                self._thread = threading.Thread(target=self._run, daemon=True)
                self._thread.start()

    def _run(self) -> None:
        before = saved = time.monotonic()
        while not self._match.finished:
            time.sleep(0.001 if self._match.to_the_end else WAKE_UP_EVERY_S)
            now = time.monotonic()
            if now - self._last_look > WAITS_WITHOUT_A_LOOK_FOR_S and not self._match.to_the_end:
                break
            self._match.watch_for(now - before, MOST_AT_ONCE)
            before = now
            if now - saved > SAVES_EVERY_S:
                saved = now
                self._match.save()
        self._match.save()
