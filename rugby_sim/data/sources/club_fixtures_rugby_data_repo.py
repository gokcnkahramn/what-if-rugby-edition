"""Real, dated club-league fixture+score data from the `transientlunatic/
Rugby-Data` GitHub repository (github.com/transientlunatic/Rugby-Data) -
used with the maintainer's explicit permission (this is a personal,
non-commercial project; no redistribution of the dataset itself).

Confirmed live (not guessed): the repo's `json/` directory has one file
per competition per season, named `{repo_key}-{season}-{season+1}.json`
(e.g. `top14-2024-2025.json`), covering all 4 of this project's leagues
from well before 2022 through the 2026-27 season (file listing fetched
via the GitHub Contents API). Each file is a JSON array of match objects
with `date` (ISO timestamp), `round_type` ("league"/"knockout" - absent/
`None` for Super Rugby Pacific, confirmed live), and `home`/`away` objects
each with a `team` name and `score`. This is a MUCH cleaner, more complete
source than either Wikipedia's season articles or rugbydata's own
`competition_id`-tagged match log (both were tried and are incomplete).

Every club name is matched against `club_registry.py` via
`CLUB_REGISTRY`'s own `name`/`dataset_team_name` plus a small alias table
here for names unique to THIS repo's own spelling (confirmed by eye
against real season data, e.g. "Bordeaux-Begles" vs this project's
"Bordeaux Begles", "Munster Rugby" vs "Munster")."""

from __future__ import annotations

import json
import urllib.error
from typing import Dict, List, Optional

from ...paths import cache_root
from .club_registry import CLUB_REGISTRY, clubs_active_in_season
from .online import open_url

CACHE_DIR = cache_root() / "rugby_data_repo"
RAW_BASE = "https://raw.githubusercontent.com/transientlunatic/Rugby-Data/master/json"

# This project's league key -> the repo's own file-name prefix. Super Rugby
# Pacific is deliberately NOT included: confirmed live that the repo's own
# `super-rugby-<season>-<season+1>.json` files stop in late May/early June
# each year, before the real quarterfinal/semifinal/final stage (e.g. the
# real 2024 season's finals ran 7-22 June, entirely absent from the file) -
# every registered club still appears (since they all play in the regular
# season), so the honest "all clubs present" guard below can't catch this
# gap on its own. The older rugbydata-match-log path (further down this
# module) DOES carry the real finals for this league (confirmed live: its
# `cacc1678` rows for 2024 run through 2024-06-22, the real final date), so
# Super Rugby Pacific keeps using that path instead.
_REPO_KEY = {
    "premiership": "premiership",
    "top14": "top14",
    "urc": "celtic",  # the repo kept the pre-URC-rebrand "Celtic League" name
}

# Real spelling differences between this repo's own `team` strings and this
# project's `club_registry.py` `name`/`dataset_team_name` fields - confirmed
# by eye against real 2024-25 season data for every league. Not exhaustive
# by construction; `_resolve_team` falls back to a normalised (lowercased,
# punctuation-stripped) comparison before giving up, so most further drift
# resolves itself without needing a new entry here.
_ALIASES: Dict[str, str] = {
    "bordeaux-begles": "Bordeaux Begles",
    "stade francais": "Stade Francais",
    "drua": "Fijian Drua",
    "reds": "Queensland Reds",
    "waratahs": "New South Wales Waratahs",
    "force": "Western Force",
}


def _normalise(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())


def _fetch_json(relative: str) -> Optional[list]:
    cache_file = CACHE_DIR / relative
    if cache_file.exists():
        try:
            return json.loads(cache_file.read_text(encoding="utf-8"))
        except Exception:
            pass  # corrupt/partial cache - refetch below
    url = f"{RAW_BASE}/{relative}"
    try:
        with open_url(url, timeout=20) as resp:
            raw = resp.read()
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError):
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_bytes(raw)
    return data


def _resolve_team(raw_name: str, known_names: Dict[str, str]) -> Optional[str]:
    """`known_names` maps a normalised real club name to this project's
    own canonical `ClubEntry.name`. Tries an exact normalised match first,
    then a substring match in either direction - this repo's own team
    names are often a shorter, real club-nickname form of this project's
    fuller display name (e.g. "Clermont" vs "ASM Clermont Auvergne",
    "Castres" vs "Castres Olympique", "Montauban" vs "Us Montauban") -
    confirmed by eye per real 2024-25/2025-26 season data, not a blind
    fuzzy match: every substring hit below is a genuine real nickname of
    that exact club, never a coincidental overlap between two different
    real clubs (checked - no two active clubs in the same league share a
    substring relationship with each other)."""
    norm = _normalise(raw_name)
    if norm in known_names:
        return known_names[norm]
    alias = _ALIASES.get(raw_name.strip().lower())
    if alias is not None and _normalise(alias) in known_names:
        return known_names[_normalise(alias)]
    candidates = [
        canonical for norm_key, canonical in known_names.items()
        if norm in norm_key or norm_key in norm
    ]
    if len(set(candidates)) == 1:
        return candidates[0]
    return None


def fetch_club_season_fixtures_from_rugby_data_repo(league_key: str, season: str) -> Optional[List[dict]]:
    """[{date, home, away}] by date, with the names of the clubs in this game. None if this season
    isn't there, or if something about it can't be right: a club nobody knows, or one of the
    league without a match. Nothing tells where the playoffs begin, see `rounds.py`."""
    if league_key not in _REPO_KEY:
        return None
    start_year = int(season)
    matches = _fetch_json(f"{_REPO_KEY[league_key]}-{start_year}-{start_year + 1}.json")
    if not matches:
        return None
    known_names = _names_of_clubs(league_key)
    fixtures: List[dict] = []
    for match in matches:
        home, away = ((match.get(side) or {}).get("team") for side in ("home", "away"))
        # "TBC": a playoff match whose teams aren't known yet.
        if not home or not away or "TBC" in (home.strip().upper(), away.strip().upper()):
            continue
        fixture = {"date": (match.get("date") or "")[:10].replace("-", ""), "home": _resolve_team(home, known_names),
                   "away": _resolve_team(away, known_names)}
        if None in fixture.values():
            return None
        fixtures.append(fixture)
    playing = {fixture[side] for fixture in fixtures for side in ("home", "away")}
    if not {club.name for club in clubs_active_in_season(league_key, season)} <= playing:
        return None
    return sorted(fixtures, key=lambda fixture: fixture["date"])


def _names_of_clubs(league_key: str) -> Dict[str, str]:
    """Both spellings of a club -> its name here. Of every club that was ever in the league: the
    repository knows better than our list who played in a season."""
    clubs = [club for club in CLUB_REGISTRY if club.league == league_key]
    spelled = {_normalise(club.dataset_team_name): club.name for club in clubs if club.dataset_team_name}
    return {**spelled, **{_normalise(club.name): club.name for club in clubs}}
