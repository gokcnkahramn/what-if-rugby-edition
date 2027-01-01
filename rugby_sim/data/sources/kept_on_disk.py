"""Keeps the result of a slow calculation on disk.

Rating one squad from the raw match data takes seconds, and opening the
transfer window needs every club there is. The raw data doesn't change once it
has been downloaded, so a finished squad is saved and read back the next time,
also after a restart:

    @kept_on_disk
    def build_club_pool(code: str, season: str) -> List[Player]: ...

Every call gets its own copy, so callers may change what they get. Arguments
become the file name: only use this for functions of codes, years and flags.
`build_club_pool.is_kept(code, season)` tells whether the result is there.

Kept results belong to one version of the data and model code (`_version`).
After any change there they are thrown away and worked out again.

A result that lacks a source (`missing_sources.py`) is kept and used as well:
nobody should wait for a download that may fail again. Once it is over an hour
old, the next start of the app tries the source again in the background
(`trying_again`).
"""

from __future__ import annotations

import functools
import hashlib
import inspect
import logging
import pickle
import shutil
import sys
import threading
import time
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, DefaultDict, Iterator, Tuple

from ...atomic_write import write_atomic
from ...paths import cache_root, shipped_cache
from .missing_sources import source_missing, watch

logger = logging.getLogger(__name__)


def _version() -> str:
    """Changes with every edit of the code a squad depends on."""
    shipped = shipped_cache()
    brought_along = next((shipped / "prepared").glob("*"), None) if shipped else None
    if brought_along:  # a packaged build has its squads with it
        return brought_along.name
    package = Path(__file__).resolve().parents[2]
    if getattr(sys, "frozen", False):  # without them, and it has no source files
        sources = [Path(sys.executable)]
    else:
        sources = sorted([*(package / "data").rglob("*.py"), *(package / "models").rglob("*.py")])
    digest = hashlib.sha1()
    for source in sources:
        digest.update(source.name.encode())
        digest.update(source.read_bytes())
    return digest.hexdigest()[:12]


# Worked out at import, like the code itself: an edit made while the app is
# running must not let results of the old code pass for the new version's.
_FOLDER = cache_root() / "prepared" / _version()

# Results that lack a source have this ending.
_INCOMPLETE = ".incomplete"
TRY_AGAIN_AFTER_S = 3600

# One lock per result: when several requests need the same squad at once, the
# first one works it out and the others wait for it.
_locks: DefaultDict[Path, threading.Lock] = defaultdict(threading.Lock)


def kept_on_disk(build: Callable) -> Callable:
    signature = inspect.signature(build)
    name = f"{build.__module__.rpartition('.')[2]}.{build.__name__}"

    def file(args: tuple, kwargs: dict) -> Path:
        call = signature.bind(*args, **kwargs)
        call.apply_defaults()
        return _FOLDER / name / ("-".join(map(str, call.arguments.values())) + ".pickle")

    @functools.wraps(build)
    def read_or_build(*args, **kwargs):
        path = file(args, kwargs)
        with _locks[path]:
            found, result = _read(path)
            if found:
                return result
            incomplete = path.with_suffix(_INCOMPLETE)
            if _will_do(incomplete):
                found, result = _read(incomplete)
                if found:
                    source_missing()
                    return result
            with watch() as sources:
                result = build(*args, **kwargs)
            _remove_older_versions()
            write_atomic(incomplete if sources.missing else path, pickle.dumps(result, pickle.HIGHEST_PROTOCOL))
            if not sources.missing:
                incomplete.unlink(missing_ok=True)
            return result

    def is_kept(*args, **kwargs) -> bool:
        path = file(args, kwargs)
        return path.exists() or _will_do(path.with_suffix(_INCOMPLETE))

    read_or_build.is_kept = is_kept
    return read_or_build


class _Mode(threading.local):
    trying_again = False


_mode = _Mode()


@contextmanager
def trying_again() -> Iterator[None]:
    """Meanwhile, on this thread, results that lack a source are worked out again
    if they are over an hour old, and with them everything that is built on them."""
    _mode.trying_again = True
    try:
        yield
    finally:
        _mode.trying_again = False


def something_to_try_again() -> bool:
    with trying_again():
        return not all(map(_will_do, _FOLDER.glob(f"*/*{_INCOMPLETE}")))


def _will_do(incomplete: Path) -> bool:
    """Is there a result that lacks a source, and is that good enough?"""
    try:
        age = time.time() - incomplete.stat().st_mtime
    except FileNotFoundError:
        return False
    return age < TRY_AGAIN_AFTER_S or not _mode.trying_again


def forget_everything() -> None:
    """Call it after the raw data itself has been replaced."""
    shutil.rmtree(_FOLDER, ignore_errors=True)


def _read(path: Path) -> Tuple[bool, Any]:
    try:
        return True, pickle.loads(path.read_bytes())
    except FileNotFoundError:
        return False, None
    except Exception as e:  # a damaged file is as good as none
        logger.warning("[kept on disk] could not read %s: %s", path, e)
        return False, None


@functools.lru_cache(maxsize=None)
def _remove_older_versions() -> None:
    for other in _FOLDER.parent.glob("*"):
        if other != _FOLDER:
            shutil.rmtree(other, ignore_errors=True)
