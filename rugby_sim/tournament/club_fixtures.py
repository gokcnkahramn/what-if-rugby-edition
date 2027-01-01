"""Who really played whom in a league or a European cup of the clubs, by season.

The first source is the `transientlunatic/Rugby-Data` repository
(`club_fixtures_rugby_data_repo.py`), which is complete. What it doesn't have comes out of the
match log of rugbydata, and that one needs care:

- It has one file for every calendar year, but most seasons begin in autumn. So a season is half
  of one file and half of the next, and both also hold halves of other seasons.
- Clubs go by their `team_id`, as the same club is there under several names.
- Some matches lack the id of their competition (`_with_untagged`), some are there twice
  (`once_each`).
"""

from __future__ import annotations

from collections import Counter
from typing import Dict, List, Set

import pandas as pd

from ..data.sources.club_fixtures_rugby_data_repo import fetch_club_season_fixtures_from_rugby_data_repo
from ..data.sources.club_registry import (
    EUROPEAN_CUP_KEYS, LEAGUE_COMPETITION_IDS, LEAGUE_SEASON_MONTHS, clubs_active_in_season,
)
from ..data.sources.rugby_data_client import fetch_season_fixture_index
from .real_fixtures import RealFixture, as_fixtures, once_each
from .rounds import rounds_of, split_regular_season_and_playoffs

# In the second calendar year of a season that begins in autumn.
_SPRING = {"01", "02", "03", "04", "05", "06"}
# It is played in spring in some years and in autumn in others, but never over New Year.
_WITHIN_ONE_YEAR = ("currie_cup",)
# Where a match without a competition can be told from a friendly, see `_with_untagged`.
_WITH_FULL_ROUNDS = ("premiership", "top14", "urc")


def load_real_club_fixtures(league: str, season: str) -> List[RealFixture]:
    """By date, playoffs included, [] if nobody knows. `season` is the year it begins in: "2024"
    is 2024-25 in Europe."""
    if league not in LEAGUE_COMPETITION_IDS:
        raise ValueError(f"Unknown club league: {league}. Options: {list(LEAGUE_COMPETITION_IDS)}")
    listed = fetch_club_season_fixtures_from_rugby_data_repo(league, season)
    if listed is not None:
        return _with_ids(league, season, listed)

    clubs, log = _clubs_of(league, season), _log_of(league, int(season))
    if not log.empty:
        log = log[log["home_team_id"].isin(clubs) & log["away_team_id"].isin(clubs)]
        log = log.assign(home=log["home_team_id"].map(clubs), away=log["away_team_id"].map(clubs))
    if log.empty:
        return []
    tagged = log[log["competition_id"].isin(LEAGUE_COMPETITION_IDS[league])]
    fixtures = as_fixtures(tagged.drop_duplicates(subset="match_id", keep="first"))
    if fixtures and league in _WITH_FULL_ROUNDS and not _all_play_equally_often(fixtures):
        fixtures = _with_untagged(fixtures, as_fixtures(log[log["competition_id"].isna()]), set(clubs.values()))
    return once_each(fixtures, days=2) if league == "super_rugby" else fixtures


def _with_ids(league: str, season: str, listed: List[dict]) -> List[RealFixture]:
    seen: Counter = Counter()
    fixtures = []
    for match in listed:
        home, away, date = match["home"], match["away"], match["date"]
        seen[date, home, away] += 1
        match_id = f"rugbydatarepo:{league}:{season}:{date}:{home}:{away}:{seen[date, home, away]}"
        fixtures.append(RealFixture(home, away, date, match_id, None))
    return fixtures


def _clubs_of(league: str, season: str) -> Dict[str, str]:
    """team id -> name. A European cup takes its clubs from every league."""
    leagues = [one for one in LEAGUE_SEASON_MONTHS if one not in EUROPEAN_CUP_KEYS] if league in EUROPEAN_CUP_KEYS else [league]
    return {club.dataset_team_id: club.name for one in leagues for club in clubs_active_in_season(one, season)}


def _log_of(league: str, start: int) -> pd.DataFrame:
    """Every match in the months of this season, whatever its competition."""
    months = LEAGUE_SEASON_MONTHS.get(league, set())
    over_new_year = league not in _WITHIN_ONE_YEAR and bool(months & _SPRING) and bool(months - _SPRING)
    logs = [fetch_season_fixture_index(str(year)) for year in ((start, start + 1) if over_new_year else (start,))]
    logs = [log for log in logs if log is not None and not log.empty]
    if not logs:
        return pd.DataFrame()

    def belongs(day: str) -> bool:
        month = day[4:6]
        return month in months and int(day[:4]) == start + (over_new_year and month in _SPRING)

    log = pd.concat(logs, ignore_index=True)
    return log[log["game_date"].map(belongs)]


def _teams(matches: List[RealFixture]) -> List[str]:
    return [team for match in matches for team in (match.home, match.away)]


def _all_play_equally_often(fixtures: List[RealFixture]) -> bool:
    league, _playoffs = split_regular_season_and_playoffs(fixtures)
    return len(set(Counter(_teams(league)).values())) <= 1


def _with_untagged(fixtures: List[RealFixture], untagged: List[RealFixture], clubs: Set[str]) -> List[RealFixture]:
    """With the matches of this league that have no competition in the log (30 of the Top 14 in
    2025-26). Not every match without one is a match of the league. It only counts if both clubs
    are missing in the same round, however far from that round it was played: matches are put off
    for weeks."""
    found: Dict[str, RealFixture] = {}
    for matches in rounds_of(fixtures):
        missing = clubs - set(_teams(matches))
        for match in untagged:
            if match.match_id not in found and {match.home, match.away} <= missing:
                found[match.match_id] = match
                missing -= {match.home, match.away}

    # By its date such a match can fall into a round in which one of the two has played already.
    everything = []
    for matches in rounds_of(sorted([*fixtures, *found.values()], key=lambda match: match.date)):
        playing: Set[str] = set()
        for match in matches:
            if not (match.match_id in found and playing & {match.home, match.away}):
                everything.append(match)
                playing |= {match.home, match.away}
    return everything
