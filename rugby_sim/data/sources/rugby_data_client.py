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

import os
import time
import urllib.request
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Optional

import pandas as pd

RAW_BASE = "https://raw.githubusercontent.com/seanyboi/rugbydata/main/data/v3"
CACHE_DIR = Path(__file__).resolve().parent.parent / "cache"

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


def _cache_path(relative: str) -> Path:
    path = CACHE_DIR / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _write_atomic(path: Path, data: bytes) -> None:
    """Writes `data` to `path` without ever letting a concurrent reader see
    a partial file. The Flask dev server runs `threaded=True` (see
    `webapp.py`), and Tournament/Season mode routinely auto-drafts many
    teams at once (e.g. every club in a league) - several of those
    requests can race to fetch the SAME under-cached parquet file (a
    team's match log, a season's combined fixture index) at the same
    time. The old code did a plain `write_bytes` with no coordination: two
    threads could both see "not cached yet", both download, and one's
    write land while another thread's `pd.read_parquet` was reading the
    same path mid-write - a truncated/corrupt file `pyarrow` can't parse,
    surfacing in the browser as a raw Flask 500 HTML page (confirmed
    live: several Top 14 clubs auto-drafting concurrently hit exactly
    this - "Unexpected token '<'" is `JSON.parse` choking on that HTML).
    Writing to a same-directory temp file first and `os.replace`-ing it
    into place is atomic on both POSIX and Windows (same volume), so
    every reader only ever sees either the old file or the fully-written
    new one, never a partial one."""
    tmp_path = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    tmp_path.write_bytes(data)
    _replace_with_retry(tmp_path, path)


def _replace_with_retry(tmp_path: Path, path: Path, attempts: int = 10) -> None:
    """`os.replace` onto an existing file is atomic on POSIX even while a
    reader has it open - but on Windows, replacing a file raises
    `PermissionError` (WinError 5, "Erişim engellendi") for as long as ANY
    process holds an open handle on the destination. Tournament mode's
    concurrent auto-draft (many clubs fetching player/team parquets on
    separate threads at once, see `_write_atomic`'s own docstring) means
    another thread's `pd.read_parquet(cache_file)` a few lines below can
    momentarily hold that handle right when this thread tries to replace
    the same path - confirmed live (Premiership auto-draft, Bristol Bears'
    player cache). The lock is only ever held for the instant of that read,
    so a short retry loop clears it without the caller ever seeing the
    error; if the destination appears mid-loop (another thread's own
    replace already landed the same bytes), drop this thread's now-redundant
    tmp file instead of still racing to replace it."""
    for attempt in range(attempts):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError:
            if attempt == attempts - 1:
                tmp_path.unlink(missing_ok=True)
                raise
            time.sleep(0.05 * (attempt + 1))


def _fetch_parquet(relative_url: str, use_cache: bool = True) -> Optional[pd.DataFrame]:
    """Fetch a parquet file from the dataset, caching the raw bytes locally."""
    cache_file = _cache_path(relative_url)
    if use_cache and cache_file.exists():
        try:
            return pd.read_parquet(cache_file, engine="pyarrow")
        except Exception:
            pass  # corrupt/partial leftover from a past race - refetch below

    url = f"{RAW_BASE}/{relative_url}"
    try:
        with urllib.request.urlopen(url, timeout=20) as resp:
            data = resp.read()
    except Exception as e:
        print(f"[rugby_data_client] could not fetch {url}: {e}")
        return None

    _write_atomic(cache_file, data)
    return pd.read_parquet(cache_file, engine="pyarrow")


@lru_cache(maxsize=None)
def fetch_team_matches(team_id: str) -> Optional[pd.DataFrame]:
    """One row per match this team played, including a `players` id list."""
    return _fetch_parquet(f"team/{team_id}.parquet")


@lru_cache(maxsize=None)
def fetch_player_history(player_id: str) -> Optional[pd.DataFrame]:
    """One row per match this player appeared in (club AND country)."""
    return _fetch_parquet(f"player/{player_id}.parquet")


@lru_cache(maxsize=None)
def fetch_player_registry() -> Optional[pd.DataFrame]:
    """The dataset's global `player_id -> player_name` index (~9,200 rows).

    This is what makes name-based cross-referencing possible: given a name
    scraped from elsewhere (e.g. Wikipedia), look it up here to find a
    `player_id` and pull that person's real stats from `fetch_player_history`,
    even if they have no caps recorded for the union/season you asked about.
    """
    return _fetch_parquet("player/player_registry.parquet")


@lru_cache(maxsize=None)
def _dataset_file_tree() -> list:
    """One GitHub API call listing every file in the dataset repo. Cached to
    disk (it's a ~5MB JSON) so later runs/processes don't need the network
    just to enumerate which `dates/*.parquet` files exist for a season."""
    cache_file = _cache_path("_file_tree.json")
    if cache_file.exists():
        import json
        try:
            return json.loads(cache_file.read_text(encoding="utf-8"))["tree"]
        except Exception:
            pass  # corrupt/partial leftover from a past race - refetch below

    import json
    url = "https://api.github.com/repos/seanyboi/rugbydata/git/trees/main?recursive=1"
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:
            data = json.loads(resp.read())
    except Exception as e:
        print(f"[rugby_data_client] could not list dataset file tree: {e}")
        return []

    _write_atomic(cache_file, json.dumps(data).encode("utf-8"))
    return data["tree"]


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
    combined_cache = _cache_path(f"dates_by_season/{season}.parquet")
    if combined_cache.exists():
        try:
            return pd.read_parquet(combined_cache, engine="pyarrow")
        except Exception:
            pass  # corrupt/partial leftover from a past race - rebuild below

    relative_paths = list_date_files(season)
    frames = []
    for rel in relative_paths:
        df = _fetch_parquet(rel)
        if df is not None and not df.empty:
            date_str = rel.split("/")[-1].replace(".parquet", "")
            df = df.assign(game_date=date_str)
            frames.append(df)
    if not frames:
        return None

    combined = pd.concat(frames, ignore_index=True)
    # Same atomic-write concern as `_fetch_parquet` - several teams/clubs
    # in the same season can race to build this combined cache at once.
    tmp_path = combined_cache.with_name(f"{combined_cache.name}.{uuid.uuid4().hex}.tmp")
    combined.to_parquet(tmp_path, engine="pyarrow")
    _replace_with_retry(tmp_path, combined_cache)
    return combined


def refresh_cache_for(team_id: str, player_ids: list[str]) -> None:
    """Force a re-pull (bypassing the on-disk cache) for a union's data."""
    _fetch_parquet(f"team/{team_id}.parquet", use_cache=False)
    fetch_team_matches.cache_clear()
    for pid in player_ids:
        _fetch_parquet(f"player/{pid}.parquet", use_cache=False)
    fetch_player_history.cache_clear()
