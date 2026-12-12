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
`competition_id`-tagged match log (both tried and found incomplete earlier
in this project's history - see git history for `club_fixtures_wiki.py`/
`club_fixtures_lnr.py`, since removed in favour of this single source).

Every club name is matched against `club_registry.py` via
`CLUB_REGISTRY`'s own `name`/`dataset_team_name` plus a small alias table
here for names unique to THIS repo's own spelling (confirmed by eye
against real season data, e.g. "Bordeaux-Begles" vs this project's
"Bordeaux Begles", "Munster Rugby" vs "Munster")."""

from __future__ import annotations

import json
import urllib.request
import urllib.error
from pathlib import Path
from typing import Dict, List, Optional

from .club_registry import CLUB_REGISTRY, clubs_active_in_season

CACHE_DIR = Path(__file__).resolve().parent.parent / "cache" / "rugby_data_repo"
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
        with urllib.request.urlopen(url, timeout=20) as resp:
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
    """Returns a list of `{"date", "home", "away"}` dicts, sorted by date
    (club names already resolved to this project's own canonical names),
    or `None` if this league+season isn't covered by the repo, or if any
    match's club names can't be resolved against the real, currently-known
    roster for that season (an honest "don't trust a partial/mis-resolved
    parse" guard, same convention as this project's other real-data
    sources). The caller's existing `split_regular_season_and_playoffs`
    (a structural, team-coverage-based heuristic) still does the regular-
    season/playoff split - this repo's own `round_type` field ("league"/
    "knockout") isn't used for that, since Super Rugby Pacific's files
    don't carry it at all (confirmed live, always `None`) and the existing
    heuristic already handles every league consistently without it."""
    repo_key = _REPO_KEY.get(league_key)
    if repo_key is None:
        return None
    start_year = int(season)
    relative = f"{repo_key}-{start_year}-{start_year + 1}.json"
    raw = _fetch_json(relative)
    if not raw:
        return None

    league_clubs = clubs_active_in_season(league_key, season)
    # Name RESOLUTION uses the full, not season-scoped, registry for this
    # league - a real match naming a club outside our recorded
    # `first_season`/`last_season` window (e.g. a real promotion/relegation
    # this project's registry hasn't been told about yet) should still
    # resolve, since the live data is the actual ground truth for who
    # played; the season-scoped `league_clubs` below is only used to
    # sanity-check that every club WE expect this season actually shows up,
    # never to reject a club the data says is there.
    all_league_clubs = [e for e in CLUB_REGISTRY if e.league == league_key]
    known_names = {_normalise(e.name): e.name for e in all_league_clubs}
    for e in all_league_clubs:
        if e.dataset_team_name:
            known_names.setdefault(_normalise(e.dataset_team_name), e.name)

    fixtures: List[dict] = []
    for m in raw:
        home_raw = (m.get("home") or {}).get("team")
        away_raw = (m.get("away") or {}).get("team")
        if not home_raw or not away_raw:
            continue
        # A still-in-progress real season (e.g. today's current season) can
        # list a future playoff slot before its real occupant is decided -
        # confirmed live, the repo marks this "TBC" ("to be confirmed").
        # That's not a resolution failure, just a fixture that hasn't
        # really happened yet - skip it rather than aborting the season.
        if home_raw.strip().upper() == "TBC" or away_raw.strip().upper() == "TBC":
            continue
        home = _resolve_team(home_raw, known_names)
        away = _resolve_team(away_raw, known_names)
        if home is None or away is None:
            return None  # unresolved club name - don't ship a partial parse
        fixtures.append({
            "date": (m.get("date") or "")[:10].replace("-", ""),
            "home": home,
            "away": away,
        })

    seen_clubs = {f["home"] for f in fixtures} | {f["away"] for f in fixtures}
    if not {e.name for e in league_clubs}.issubset(seen_clubs):
        return None
    fixtures.sort(key=lambda f: f["date"])
    return fixtures
