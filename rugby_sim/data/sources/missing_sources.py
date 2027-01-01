"""Keeps track of results that had to do without a source.

When a download fails, whatever needed it is still worked out from the rest.
Such a result has holes: it must not be kept for the next time, and neither
must anything that was built on it.

    with watch() as sources:
        squad = build_squad()
    if not sources.missing:
        keep(squad)

Downloaders report with `source_missing()`. A function that holds what it read
in memory has to be `@remembered` instead of `@lru_cache`, so that a missing
source is reported again each time its result is used.
"""

from __future__ import annotations

import functools
import threading
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, List, Tuple


class Sources:
    missing = False


class _Watches(threading.local):
    """The `watch`es that are open on this thread."""

    def __init__(self) -> None:
        self.open: List[Sources] = []


_watches = _Watches()


def source_missing() -> None:
    for sources in _watches.open:
        sources.missing = True


@contextmanager
def watch() -> Iterator[Sources]:
    sources = Sources()
    _watches.open.append(sources)
    try:
        yield sources
    finally:
        _watches.open.remove(sources)


def remembered(build: Callable) -> Callable:
    results: Dict[tuple, Tuple[Any, bool]] = {}

    @functools.wraps(build)
    def read_or_build(*args):
        found = results.get(args)
        if found is None:
            with watch() as sources:
                result = build(*args)
            found = results[args] = (result, sources.missing)
        elif found[1]:
            source_missing()
        return found[0]

    read_or_build.cache_clear = results.clear
    return read_or_build
