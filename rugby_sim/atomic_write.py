"""Writes a file so that nobody ever sees half of it.

The app answers requests on several threads and the tests run in several
processes, all on the same cache folder, so one of them can read a file at
the very moment another one writes it.
"""

from __future__ import annotations

import os
import time
import uuid
from pathlib import Path


def write_atomic(path: Path, data: bytes) -> None:
    """Writes a file next to `path` first and swaps it in once it is
    complete. A crash halfway leaves the previous file untouched."""
    path.parent.mkdir(parents=True, exist_ok=True)
    unfinished = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        unfinished.write_bytes(data)
        _swap_in(unfinished, path)
    finally:
        unfinished.unlink(missing_ok=True)


def _swap_in(unfinished: Path, path: Path, attempts: int = 10) -> None:
    """Windows refuses to replace a file while anybody has it open. That only
    lasts as long as one read, so a few short waits are enough."""
    for attempt in range(attempts):
        try:
            os.replace(unfinished, path)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.05 * (attempt + 1))
