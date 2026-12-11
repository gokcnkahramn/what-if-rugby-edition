"""Real, dated historical rugby club Elo ratings.

Source: Sport Eden (https://sporteden.com/rankings/elo/rugby/download),
month-end ratings, CSV files vendored here per year (2022-2026 at the time
this was added). Licence: CC BY 4.0
(https://creativecommons.org/licenses/by/4.0/) - this project credits
"Sport Eden Elo (https://sporteden.com)" as required (see README's data
sources section). Terms: https://sporteden.com/legal/data-use.

Each file's own header comment records its retrieval date. Columns:
`date,team_id,team,country,country_code,elo,change`. Coverage was
confirmed live (not assumed) against this project's own 51-club registry -
see `club_registry.ClubEntry.sport_eden_team`'s docstring for exactly
which clubs matched and why some (all Super Rugby Pacific, 4 URC clubs)
honestly do not.
"""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Dict, Optional

_DATA_DIR = Path(__file__).parent

_cache: Dict[int, Dict[str, list]] = {}


def _load_year(year: int) -> Dict[str, list]:
    """Return {team_name: [(date_str, elo_float), ...]} sorted by date, for one calendar year."""
    if year in _cache:
        return _cache[year]
    path = _DATA_DIR / f"sport-eden-elo-rugby-normal-{year}.csv"
    by_team: Dict[str, list] = {}
    if path.exists():
        with open(path, encoding="utf-8-sig") as f:
            lines = [line for line in f if not line.startswith("#")]
        for row in csv.DictReader(io.StringIO("".join(lines))):
            by_team.setdefault(row["team"], []).append((row["date"], float(row["elo"])))
        for rows in by_team.values():
            rows.sort(key=lambda r: r[0])
    _cache[year] = by_team
    return by_team


def latest_elo_as_of(team_name: str, year: int) -> Optional[float]:
    """Most recent real Elo rating for `team_name` at or before the end of `year`.

    Falls back to the latest rating in the nearest earlier year on file if
    `year` itself has no rows for this team (e.g. a club promoted mid-dataset).
    Returns None if the team has no coverage at all (honest gap, not invented).
    """
    for y in range(year, 2021, -1):
        rows = _load_year(y).get(team_name)
        if rows:
            return rows[-1][1]
    return None
