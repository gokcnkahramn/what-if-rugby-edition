"""Works squads out ahead of time, in other processes.

Rating every squad of every season is minutes of computing. Inside the app
that would slow down each click meanwhile, so worker processes do it and leave
the results on disk (`kept_on_disk.py`), where the app finds them.
"""

from __future__ import annotations

import logging
import multiprocessing
import os
import threading
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from typing import Callable, Dict, Iterable, List, Sequence, Set, Tuple

from .club_pool_builder import build_club_pool
from .club_registry import CLUBS_BY_CODE

logger = logging.getLogger(__name__)

Call = Tuple[Callable, tuple]  # a `kept_on_disk` function and its arguments

# One preparation at a time. Whoever asks for a second one waits, and then
# usually finds most of its squads ready.
_preparing = threading.Lock()
# What has been tried is not tried again: a squad that still isn't there can't
# be built at all.
_tried: Set[Call] = set()


def prepare(groups: Iterable[List[Call]]) -> None:
    """Works out whatever isn't kept yet and returns once it is. One process
    works through a whole group, so calls that read the same raw data belong
    in the same one."""
    with _preparing:
        missing = [[call for call in group if call not in _tried and not call[0].is_kept(*call[1])] for group in groups]
        missing = sorted(filter(None, missing), key=len, reverse=True)  # the longest job first
        if not missing:
            return
        _tried.update(call for group in missing for call in group)
        # A third of the computer: the app has to stay quick meanwhile.
        workers = min(len(missing), max(1, (os.cpu_count() or 1) // 3))
        with ProcessPoolExecutor(workers, initializer=_end_with_the_app) as processes:
            list(processes.map(_work_out, missing))


def prepare_clubs(seasons: Sequence[str]) -> None:
    """Every club of every league, which is what the transfer window needs."""
    by_league: Dict[str, List[Call]] = defaultdict(list)
    for club in CLUBS_BY_CODE.values():
        by_league[club.league] += [(build_club_pool, (club.code, season)) for season in seasons]
    prepare(by_league.values())


def in_a_process(work: Callable[[], None]) -> None:
    """Something long that isn't about single squads. Returns once it is done."""
    with ProcessPoolExecutor(1, initializer=_end_with_the_app) as process:
        process.submit(work).result()


def _end_with_the_app() -> None:
    """Runs first in every worker. The app may be stopped in the middle of a
    preparation, and nobody would tell the workers."""
    app = multiprocessing.parent_process()
    if app is None:  # no worker process, but the app itself
        return

    def wait() -> None:
        app.join()
        os._exit(0)

    threading.Thread(target=wait, daemon=True).start()


def _work_out(group: List[Call]) -> None:
    for build, arguments in group:
        try:
            build(*arguments)
        except Exception as e:  # whoever asks for this one gets the error again
            logger.warning("[prepare] %s%s: %s", build.__name__, arguments, e)
