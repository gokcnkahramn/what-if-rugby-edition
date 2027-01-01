"""Where the app keeps what it writes, the same place for everybody who asks.

Run from source that is `rugby_sim/data/cache`. A packaged build (`rugby_sim.spec`) has its
own files in a folder that is replaced with every new version, so it writes to the user's
app data instead.

Imports nothing else of this package: nearly every module needs it first.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional


def cache_root() -> Path:
    """Downloads and everything that is worked out from them. Whoever writes there makes the folder."""
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "WhatIfRugbyEdition"
    else:
        base = Path(__file__).resolve().parent
    return base / "data" / "cache"


def shipped_cache() -> Optional[Path]:
    """The part of a cache that a packaged build brings along (`shipped_data.py`)."""
    folder = Path(getattr(sys, "_MEIPASS", "")) / "shipped_cache"
    return folder if getattr(sys, "frozen", False) and folder.is_dir() else None


def save_root() -> Path:
    """The player's own progress: saved games and the stars of Classic Matches. Next to the
    downloads unless `RUGBY_SIM_SAVE_DIR` says otherwise. The tests set it (`tests/conftest.py`),
    so they can never touch a real save."""
    override = os.environ.get("RUGBY_SIM_SAVE_DIR")
    return Path(override) if override else cache_root()
