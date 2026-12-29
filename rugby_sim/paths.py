"""Shared filesystem path for writable cache/checkpoint data - a single
source of truth so the Wikipedia/rugbydata scrape cache, season checkpoints,
and Classic Matches progress all land in the right place whether running
from source (`python -m rugby_sim.webapp`) or from a packaged, Python-less
build (PyInstaller).

A PyInstaller `--onefile` executable extracts its bundled files to a FRESH
temp directory (`sys._MEIPASS`) on every single launch, then deletes that
directory on exit - any `__file__`-relative path computed from inside the
frozen bundle silently points into that ephemeral temp dir, so anything
written there (season checkpoints, Classic Matches progress, the scrape
cache) would vanish the moment the app closes instead of persisting between
sessions like it does today. When frozen, writable data instead goes to a
persistent per-user app-data folder. Read-only bundled assets
(`rugby_sim/web/...`, served via `--add-data`) are unaffected by this -
re-extracting them fresh on every run is fine, the app never writes to them.

Deliberately a standalone module with no imports from the rest of this
package (just the standard library) - every one of its callers (top-level
`api_*.py` modules, `data/sources/*.py` modules) needs this before almost
anything else is safe to import, so it must not risk a circular import.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def cache_root() -> Path:
    """The cache directory's root - `rugby_sim/data/cache` (unchanged, same
    place it's always been) when running from source, or
    `%LOCALAPPDATA%/WhatIfRugbyEdition/cache` (falling back to the user's
    home directory if `LOCALAPPDATA` isn't set, e.g. on non-Windows) when
    running from a frozen build. Does not create the directory itself -
    every caller already creates whatever it needs lazily, right before its
    own first write, exactly as it did before this helper existed."""
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "WhatIfRugbyEdition"
    else:
        base = Path(__file__).resolve().parent
    return base / "data" / "cache"
