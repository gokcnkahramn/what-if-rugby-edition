"""Who really played whom: the matches of a competition of national teams in one year
(`named_tournaments.py`), out of the match log of rugbydata. Those of the clubs are in
`club_fixtures.py`."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Set

import pandas as pd

from ..data.sources.nations_championship_2026 import fetch_nations_championship_2026_fixtures
from ..data.sources.rugby_data_client import fetch_season_fixture_index
from ..data.sources.six_nations_2027 import fetch_six_nations_2027_fixtures
from ..data.sources.union_registry import ALL_TEAM_IDS
from .dates import days_after, days_between
from .named_tournaments import NOT_HELD, NOT_IN_THE_LOG, OTHER_MONTHS, TEST_MATCHES, TOURNAMENTS, list_tournaments
from .world_cup_2027 import OPENING_DAY

WORLD_CUP_DAYS = 55

# The log writes "Usa", everything else here "USA".
_DISPLAY_NAMES = {name: nation for _team_id, name, nation in ALL_TEAM_IDS.values()}


@dataclass
class RealFixture:
    home: str
    away: str
    date: str  # YYYYMMDD
    match_id: str
    competition_id: Optional[str]


def as_fixtures(matches: pd.DataFrame) -> List[RealFixture]:
    """By date. `matches`: rows of the log with the names of both teams as `home` and `away`."""
    return [
        RealFixture(row["home"], row["away"], str(row["game_date"]), row["match_id"],
                    row["competition_id"] if pd.notna(row["competition_id"]) else None)
        for _, row in matches.sort_values("game_date").iterrows()
    ]


def once_each(fixtures: List[RealFixture], days: int = 1) -> List[RealFixture]:
    """Without the second entry of a match that is in the log on two days in a row, the day it
    had at home and the one it had elsewhere. Needs them by date."""
    last: Dict[tuple, str] = {}
    once = []
    for fixture in fixtures:
        teams = (fixture.home, fixture.away)
        if teams not in last or days_between(last[teams], fixture.date) > days:
            once.append(fixture)
        last[teams] = fixture.date
    return once


def load_real_fixtures(tournament_key: str, season: str) -> List[RealFixture]:
    """By date, [] if it wasn't held or nobody knows."""
    if tournament_key not in TOURNAMENTS:
        raise ValueError(f"Unknown tournament: {tournament_key}. Options: {list_tournaments()}")
    if tournament_key == TEST_MATCHES:
        return load_international_test_matches(season)
    edition, tournament = (tournament_key, season), TOURNAMENTS[tournament_key]
    if edition in NOT_HELD:
        return []
    log = _log_of(season)
    teams, months = tournament.teams, OTHER_MONTHS.get(edition, tournament.months)
    if not log.empty:
        log = log[log["home_team"].isin(teams) & log["away_team"].isin(teams) & log["game_date"].str.slice(4, 6).isin(months)]
    if log.empty:
        return _from_wikipedia(tournament_key, season)
    missing = [RealFixture(home, away, date, f"{season}-{home}-{away}", None) for home, away, date in NOT_IN_THE_LOG.get(edition, ())]
    return sorted(once_each(as_fixtures(_best_rows(log))) + missing, key=lambda fixture: fixture.date)


def load_international_test_matches(season: str) -> List[RealFixture]:
    """What two countries of this game played outside of any competition. The log has no id of
    its own for that, so these are the matches that no tournament has claimed."""
    log = _log_of(season)
    nations = {nation for _team_id, _name, nation in ALL_TEAM_IDS.values()}
    if not log.empty:
        log = log[log["home"].isin(nations) & log["away"].isin(nations) & (log["home"] != log["away"])]
    opening_day = OPENING_DAY.get(int(season))
    if opening_day and not log.empty:  # a World Cup is in the log as test matches
        log = log[~log["game_date"].between(opening_day, days_after(opening_day, WORLD_CUP_DAYS))]
    if log.empty:
        return []
    claimed: Set[tuple] = {
        (*sorted((fixture.home, fixture.away)), days_after(fixture.date, off))
        for key in TOURNAMENTS if key != TEST_MATCHES
        for fixture in load_real_fixtures(key, season) for off in (-1, 0, 1)
    }
    free = [match not in claimed for match in _teams_and_day(log)]
    return once_each(as_fixtures(_best_rows(log[free])))


def _log_of(season: str) -> pd.DataFrame:
    """Everything of that year, with the names this game uses as `home` and `away`."""
    log = fetch_season_fixture_index(season)
    if log is None or log.empty:
        return pd.DataFrame()
    names = {side: log[f"{side}_team"].map(lambda name: _DISPLAY_NAMES.get(name, name)) for side in ("home", "away")}
    return log.assign(game_date=log["game_date"].astype(str), **names)


def _teams_and_day(log: pd.DataFrame) -> List[tuple]:
    return [(*sorted((home, away)), day) for home, away, day in zip(log["home"], log["away"], log["game_date"])]


def _best_rows(log: pd.DataFrame) -> pd.DataFrame:
    """One row for every match. Some are there twice, with and without a competition. Two teams
    can meet again a week later, so the day counts as well."""
    rows = log.assign(match=_teams_and_day(log), has_competition=log["competition_id"].notna())
    rows = rows.sort_values(by=["match", "has_competition"], ascending=[True, False])
    return rows.drop_duplicates(subset="match", keep="first")


def _from_wikipedia(tournament_key: str, season: str) -> List[RealFixture]:
    """Of the two tournaments whose fixtures are known but not in the log yet."""
    fetch, name = {
        ("nations_championship", "2026"): (fetch_nations_championship_2026_fixtures, "nc2026"),
        ("six_nations", "2027"): (fetch_six_nations_2027_fixtures, "sn2027"),
    }.get((tournament_key, season), (list, ""))
    return [
        RealFixture(match.home, match.away, match.date, match_id=f"{name}-r{match.round_no}-{match.home}-{match.away}",
                    competition_id=f"{tournament_key}_{season}_wikipedia")
        for match in fetch()
    ]
