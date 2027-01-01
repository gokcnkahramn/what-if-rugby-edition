"""Thin client over the `seanyboi/rugbydata` GitHub dataset (v3 schema).

The published `rugbypy` PyPI package (v2.0.0) still points at `data/v2/...`
URLs in that repo, which now 404 - the dataset moved to `data/v3/...` with a
different, richer layout (per-team match log with a `players` id list, and
per-player match-by-match box scores including `position`). This client
talks to the v3 layout directly instead of depending on the stale package.

Every fetch is cached to disk under `rugby_sim/data/cache/` (gitignored) so
the simulator never needs the network to run once a union has been pulled.
"""

from __future__ import annotations

import difflib
import json
import logging
import socket
import time
import urllib.error
from pathlib import Path
from typing import List, Optional, Sequence

import pandas as pd
import pyarrow.parquet as parquet

from ...atomic_write import write_atomic
from ...paths import cache_root
from .missing_sources import remembered, source_missing
from .online import open_url

logger = logging.getLogger(__name__)

RAW_BASE = "https://raw.githubusercontent.com/seanyboi/rugbydata/main/data/v3"
CACHE_DIR = cache_root()

# Competitions that count as a "national team" cap for pool-building purposes.
# (Club comps like Top 14 / URC / Super Rugby are deliberately excluded.)
INTERNATIONAL_COMPETITIONS = {
    "7a1361e7": "Six Nations",
    "423a2845": "Rugby Championship",
    "96c775f2": "International Test Match",
    "5a4d4920": "Rugby World Cup",
    "f44ef210": "Autumn Nations Series",
    "d1999468": "Pacific Nations Cup",
    "05d59524": "Rugby Europe Championship",
}


def fuzzy_match_name(name: str, candidates: Sequence[str], n: int = 1, cutoff: float = 0.93) -> List[str]:
    """Near-identical-spelling match for the "same real person, different
    name spelling across two data sources" problem - a strict cutoff
    (0.93) so this only ever catches a near-identical spelling, never a
    loose/coincidental one. Shared by `club_pool_builder.py` and
    `known_players.py`, which both have this exact need against two
    different data sources."""
    # Most candidates are too short or too long to reach the cutoff. difflib
    # finds that out as well, only ten times slower.
    possible = [c for c in candidates if 2.0 * min(len(c), len(name)) / (len(c) + len(name) or 1) >= cutoff]
    return difflib.get_close_matches(name, possible, n=n, cutoff=cutoff)


def cached_file(relative_url: str) -> Path:
    """Where a file of the dataset is kept. It is empty when the dataset
    doesn't have that file: a few players in the match logs have none."""
    return CACHE_DIR / relative_url


def _download(url: str, timeout: int = 20) -> Optional[bytes]:
    """Empty bytes if there is no such file, None if it can't be reached. A
    connection that breaks off gets a second chance, no connection doesn't."""
    for last_try in (False, True):
        try:
            with open_url(url, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return b""
            problem = e
        except Exception as e:
            problem = e
        if last_try or isinstance(getattr(problem, "reason", None), socket.gaierror):
            break
        time.sleep(2)
    logger.warning("could not fetch %s: %s", url, problem)
    source_missing()
    return None


def refresh(relative_url: str) -> bool:
    """Replaces our copy with what the dataset has now. False if that can't be
    reached; the old copy, if there is one, stays."""
    data = _download(f"{RAW_BASE}/{relative_url}")
    if data is None:
        return False
    write_atomic(cached_file(relative_url), data)
    return True


def _read_parquet(file: Path) -> Optional[pd.DataFrame]:
    try:
        with parquet.ParquetFile(file) as table:  # small files: faster than `pd.read_parquet`
            return table.read(use_threads=False).to_pandas(use_threads=False)
    except Exception as e:
        logger.warning("could not read %s: %s", file, e)
        return None


def _fetch_parquet(relative_url: str) -> Optional[pd.DataFrame]:
    """One table of the dataset, downloaded the first time it is needed."""
    file = cached_file(relative_url)
    if not file.exists() and not refresh(relative_url):
        return None
    if file.stat().st_size == 0:
        return None
    table = _read_parquet(file)
    if table is None and refresh(relative_url):  # our copy was damaged
        table = _read_parquet(file)
    return table


@remembered
def fetch_team_matches(team_id: str) -> Optional[pd.DataFrame]:
    """One row per match this team played, including a `players` id list."""
    return _fetch_parquet(f"team/{team_id}.parquet")


@remembered
def fetch_player_history(player_id: str) -> Optional[pd.DataFrame]:
    """One row per match this player appeared in (club AND country)."""
    return _fetch_parquet(f"player/{player_id}.parquet")


@remembered
def fetch_player_registry() -> Optional[pd.DataFrame]:
    """The dataset's global `player_id -> player_name` index (~9,200 rows).

    This is what makes name-based cross-referencing possible: given a name
    scraped from elsewhere (e.g. Wikipedia), look it up here to find a
    `player_id` and pull that person's real stats from `fetch_player_history`,
    even if they have no caps recorded for the union/season you asked about.
    """
    return _fetch_parquet("player/player_registry.parquet")


@remembered
def _dataset_file_tree() -> list:
    """Every file in the dataset's repository, from one GitHub API call. Also
    kept on disk (about 5 MB)."""
    file = cached_file("_file_tree.json")
    try:
        return json.loads(file.read_text(encoding="utf-8"))["tree"]
    except (OSError, ValueError, KeyError):
        pass  # not there yet, or damaged
    data = _download("https://api.github.com/repos/seanyboi/rugbydata/git/trees/main?recursive=1", timeout=30)
    if not data:
        return []
    write_atomic(file, data)
    return json.loads(data)["tree"]


def list_date_files(season: str) -> list[str]:
    """Every `data/v3/dates/<season>....parquet` path for a given season."""
    tree = _dataset_file_tree()
    prefix = f"data/v3/dates/{season}"
    return sorted(
        entry["path"][len("data/v3/"):]
        for entry in tree
        if entry.get("path", "").startswith(prefix)
    )


def fetch_season_fixture_index(season: str) -> Optional[pd.DataFrame]:
    """All fixtures (home/away team + id, competition_id, match_id) for a
    whole season, concatenated from the daily `dates/*.parquet` index files
    and cached as one combined file so repeat calls are instant."""
    combined_file = cached_file(f"dates_by_season/{season}.parquet")
    if combined_file.exists():
        combined = _read_parquet(combined_file)
        if combined is not None:
            return combined

    relative_urls = list_date_files(season)
    days = []
    for relative_url in relative_urls:
        day = _fetch_parquet(relative_url)
        if day is not None and not day.empty:
            days.append(day.assign(game_date=relative_url.split("/")[-1].replace(".parquet", "")))
    if not days:
        return None
    combined = pd.concat(days, ignore_index=True)
    if all(cached_file(relative_url).exists() for relative_url in relative_urls):  # else some couldn't be reached
        write_atomic(combined_file, combined.to_parquet(engine="pyarrow"))
    return combined
