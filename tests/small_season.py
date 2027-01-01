"""A season of four clubs with made-up squads that plays through in seconds.

`small_world(monkeypatch)` replaces the real fixture lists and squads. The season itself, its
market and the next one are the real code, so the tests see what the game would do with a
full league.
"""

from __future__ import annotations

import random
from typing import List

from rugby_sim import api_season, season_run
from rugby_sim.career import seasons, whereabouts
from rugby_sim.career.career import Career
from rugby_sim.data.sources.club_registry import CLUBS_BY_CODE
from rugby_sim.fixture_pause import finish_user_fixture
from rugby_sim.models.position import Position
from rugby_sim.season_run import SeasonRun
from rugby_sim.tournament import club_leagues, season_plan, tournament
from rugby_sim.tournament.real_fixtures import RealFixture
from rugby_sim.tournament.season import SeasonSession
from rugby_sim.tournament.season_plan import SeasonFixtureBlock
from tests.app_client import play_out
from tests.squads import make_player

MY_CLUB, LEAGUE = "BRI", "premiership"
ENTRIES = [CLUBS_BY_CODE[code] for code in ("BRI", "BAT", "HAR", "SAL")]
CLUBS = [entry.name for entry in ENTRIES]
MY_TEAM = CLUBS[0]
MATCHES_PER_BLOCK = 6
NEW_PLAYER = "Free agent"  # the beginning of the names of those without a club


def round_robin_fixtures(year: int = 2025) -> List[RealFixture]:
    """Three rounds a week apart, every club plays every other club once."""
    a, b, c, d = CLUBS
    rounds = [[(a, b), (c, d)], [(c, a), (d, b)], [(a, d), (b, c)]]
    return [
        RealFixture(home, away, date=f"{year}09{7 * (i + 1):02d}", match_id=f"{i}{j}", competition_id="test")
        for i, matches in enumerate(rounds) for j, (home, away) in enumerate(matches)
    ]


def make_pool(name: str, size_per_position: int = 2) -> list:
    """A club squad with `size_per_position` players for every position."""
    rng = random.Random(name)
    return [
        make_player(f"{name} {position.value} {number}", position, rng, level=66 - 4 * number)
        for number in range(size_per_position) for position in Position
    ]


def small_world(monkeypatch, pool=make_pool) -> None:
    """`pool(name)`: the squad of a club. New objects every time, like the real loader that
    reads a squad from file. One more player for every position was at a club until 2024."""
    def squad_of(name: str, season: str) -> list:
        return pool(name) + (pool(NEW_PLAYER)[:15] if name == CLUBS[1] and season == "2024" else [])

    def fixtures(league: str, season: str) -> List[RealFixture]:
        return round_robin_fixtures(int(season)) if league not in ("champions_cup", "challenge_cup") else []

    for module in (club_leagues, season_run, season_plan):
        monkeypatch.setattr(module, "load_real_club_fixtures", fixtures)
    monkeypatch.setattr(club_leagues, "borrow_playoff_shape", lambda league, season: [])
    for module in (tournament, seasons):
        monkeypatch.setattr(module, "club_legacy_rating", lambda code, team: 66.0)
    monkeypatch.setattr(whereabouts, "CLUB_POOLS", {
        entry.code: lambda season, name=entry.name: squad_of(name, season) for entry in ENTRIES})
    monkeypatch.setattr(whereabouts, "CLUBS_BY_LEAGUE", {LEAGUE: ENTRIES})
    monkeypatch.setattr(whereabouts, "clubs_active_in_season", lambda league, season: ENTRIES)
    monkeypatch.setattr(whereabouts, "prepare_clubs", lambda seasons: None)
    monkeypatch.setattr(whereabouts, "age_in", lambda player, year: 27)  # nobody knows when they were born


def new_season(blocks: int = 1, engine: str = "old", **fields) -> SeasonSession:
    """Without its summer."""
    squad = make_pool(MY_TEAM)
    for player in squad:
        player.salary, player.contract_years_left = 50_000, 2
    return SeasonSession(**{
        "nation_code": MY_CLUB, "year": 2025, "team_kind": "club", "my_team": MY_TEAM, "engine": engine, "career": Career(luck=1),
        "blocks": [SeasonFixtureBlock("real_club", key, f"{key} 2025", CLUBS) for key in ("urc", "currie_cup")[:blocks]],
        "squad": squad, **fields,
    })


def start(session: SeasonSession) -> str:
    session.save_id = api_season.SEASONS_OPEN.add(session)
    session.start(SeasonRun(session))
    return session.save_id


def play_my_match(session: SeasonSession) -> None:
    """Plays the match the season waits for and lets it go on."""
    play_out(session.match)
    assert finish_user_fixture(session) is None


def next_stop(session: SeasonSession) -> None:
    if session.status == "paused":
        play_my_match(session)
    else:
        assert session.status == "transfer_window", session.error
        session.continue_to_next_stop()


def to_my_next_match(session: SeasonSession) -> None:
    """Plays the one that is on, and buys nobody if the window opens on the way."""
    next_stop(session)
    while session.status == "transfer_window":
        next_stop(session)


def play_to_the_end(session: SeasonSession) -> None:
    while session.status in ("paused", "transfer_window"):
        next_stop(session)
    assert session.status == "finished", session.error
