"""Saved games on disk, so the user can close the page or restart the game and carry on, in
every mode.

`<id>.save` has the game itself. A competition saves its setup (squads, tactics, engine,
fixtures) and every match that has been played. Loading it starts the same competition again
and hands those results back in order (`Tournament(saved_results=...)`). Tables, form,
layoffs and brackets are worked out from the results by the same code as the first time, so
they are not saved and can never disagree with them.

`<id>.match` is the match the user is in the middle of (`match_sessions/record.py`). It is
written every few seconds while the other file stays as it is. It belongs to the save as long
as both have the same number of `results`. Whatever is left of an earlier match is not.

Both files are two pickles in a row: a small summary for the list of saves, then the content.
Reading the list never has to open the large part.
"""

from __future__ import annotations

import logging
import pickle
import time
import uuid
from pathlib import Path
from typing import List, Optional

from .atomic_write import write_atomic
from .paths import save_root

logger = logging.getLogger(__name__)

# Raise it whenever the content changes in a way older code can't read, and
# teach `read_save`'s callers to convert the previous version.
SAVE_VERSION = 4
# Before 3 there was no team sheet: a season starts one with its next match. Before 4 there was
# only one season (see `season_saves.py`).
READABLE_VERSIONS = (2, 3, 4)


def _folder() -> Path:
    return save_root() / "saves"


def _path(save_id: str, kind: str = "save") -> Path:
    if not save_id.replace("-", "").isalnum():  # ids come from the browser
        raise FileNotFoundError(f"not a save id: {save_id!r}")
    return _folder() / f"{save_id}.{kind}"


def new_save_id() -> str:
    return uuid.uuid4().hex[:12]


def write_save(save_id: str, summary: dict, content: dict) -> None:
    """`summary` needs whatever the list of saves shows (mode, title, ...) and `results`, how
    many matches are over; id, version and time are added here. The file is replaced in one
    step, so a crash while writing leaves the previous save intact."""
    _write(_path(save_id), {**summary, "id": save_id, "version": SAVE_VERSION}, content)


def _write(path: Path, summary: dict, content: object) -> None:
    write_atomic(path, pickle.dumps({**summary, "saved_at": time.time()}) + pickle.dumps(content))


def _summary(path: Path) -> Optional[dict]:
    """None if there is no such file, or nobody can read it: a damaged one must not hide the
    good ones."""
    try:
        with open(path, "rb") as f:
            return pickle.load(f)
    except FileNotFoundError:
        return None
    except Exception as e:
        logger.warning("[saves] could not read %s: %s", path, e)
        return None


def list_saves(mode: Optional[str] = None) -> List[dict]:
    """Summaries of all saves (of one mode), the most recent first. `match` in each of them is
    the summary of the match the user is in the middle of, or None."""
    found = []
    for path in _folder().glob("*.save"):
        summary = _summary(path)
        if summary is None or mode not in (None, summary.get("mode")):
            continue
        match = _summary(_path(summary["id"], "match"))
        if match and match["results"] != summary.get("results"):
            match = None
        found.append({**summary, "match": match, "saved_at": (match or summary)["saved_at"]})
    return sorted(found, key=lambda s: s["saved_at"], reverse=True)


def is_saved(save_id: str) -> bool:
    return _path(save_id).exists()


def read_save(save_id: str) -> dict:
    """The content of one save. Raises FileNotFoundError or ValueError with a
    message the user can read."""
    with open(_path(save_id), "rb") as f:
        summary = pickle.load(f)
        if summary["version"] not in READABLE_VERSIONS:
            raise ValueError(f"This save was made by another version of the game (version {summary['version']}).")
        return pickle.load(f)


def write_match(save_id: str, results: int, summary: dict, record: object) -> None:
    _write(_path(save_id, "match"), {**summary, "results": results}, record)


def read_match(save_id: str, results: int) -> Optional[object]:
    """The record of the match that comes after so many results, None if it hasn't begun."""
    summary = _summary(_path(save_id, "match"))
    if summary is None or summary["results"] != results:
        return None
    try:
        with open(_path(save_id, "match"), "rb") as f:
            pickle.load(f)
            return pickle.load(f)
    except Exception as e:  # the game goes on without it, with this match from the beginning
        logger.warning("[saves] could not read the match of %s: %s", save_id, e)
        return None


def delete_match(save_id: str) -> None:
    """When its number of results says nothing any more, because another season begins."""
    _path(save_id, "match").unlink(missing_ok=True)


def delete_save(save_id: str) -> None:
    for kind in ("save", "match"):
        _path(save_id, kind).unlink(missing_ok=True)
