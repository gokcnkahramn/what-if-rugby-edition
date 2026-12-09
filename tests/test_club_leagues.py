"""Unit tests for domestic club-league configuration
(`rugby_sim/data/sources/club_registry.py`) and the real-season-window /
playoff-split logic (`rugby_sim/tournament/real_fixtures.py`). Deliberately
network-free: every test either checks the static registry itself or builds
its own small, synthetic `RealFixture` lists rather than hitting the real
rugbydata dataset - the season-window stitching and playoff-detection logic
is pure and deterministic, so it doesn't need real data to be tested
correctly (see `test_transfers.py` for the same convention applied to the
transfer system).
"""

from __future__ import annotations

from rugby_sim.data.sources.club_registry import (
    CLUB_REGISTRY,
    CLUBS_BY_CODE,
    LEAGUE_COMPETITION_IDS,
    LEAGUE_DISPLAY_NAMES,
    LEAGUE_SEASON_MONTHS,
)
from rugby_sim.tournament.real_fixtures import (
    RealFixture,
    _group_fixtures_into_rounds,
    split_regular_season_and_playoffs,
)


# -- club_registry.py static integrity ----------------------------------

def test_every_club_has_a_unique_code():
    codes = [e.code for e in CLUB_REGISTRY]
    assert len(codes) == len(set(codes))


def test_every_club_has_a_real_dataset_team_id():
    for e in CLUB_REGISTRY:
        assert e.dataset_team_id, f"{e.name} ({e.code}) has no dataset_team_id"


def test_four_leagues_with_the_expected_real_club_counts():
    # Confirmed real league sizes (see club_registry.py's own docstring):
    # Premiership 10, Top 14 14, URC 16, Super Rugby Pacific 11 = 51 total.
    counts = {}
    for e in CLUB_REGISTRY:
        counts[e.league] = counts.get(e.league, 0) + 1
    assert counts.get("premiership") == 10
    assert counts.get("top14") == 14
    assert counts.get("urc") == 16
    assert counts.get("super_rugby") == 11
    assert sum(counts.values()) == 51


def test_clubs_by_code_matches_registry():
    assert len(CLUBS_BY_CODE) == len(CLUB_REGISTRY)
    for e in CLUB_REGISTRY:
        assert CLUBS_BY_CODE[e.code] is e


def test_every_in_scope_league_has_competition_ids_season_months_and_display_name():
    for league in ("premiership", "top14", "urc", "super_rugby"):
        assert league in LEAGUE_COMPETITION_IDS and LEAGUE_COMPETITION_IDS[league]
        assert league in LEAGUE_SEASON_MONTHS and LEAGUE_SEASON_MONTHS[league]
        assert league in LEAGUE_DISPLAY_NAMES and LEAGUE_DISPLAY_NAMES[league]


def test_northern_hemisphere_leagues_wrap_the_calendar_year_super_rugby_does_not():
    # Premiership/Top14/URC real season runs Sept(Y)-June(Y+1) - both a
    # "spring" month (01-06) and an "autumn" month (08-12) appear in the
    # same league's real season window. Super Rugby Pacific (Feb-June)
    # never wraps a calendar year.
    spring = {"01", "02", "03", "04", "05", "06"}
    for league in ("premiership", "top14", "urc"):
        months = LEAGUE_SEASON_MONTHS[league]
        assert months & spring and months - spring
    assert not (LEAGUE_SEASON_MONTHS["super_rugby"] - spring)


# -- real_fixtures.py: round-grouping / playoff-split --------------------

def _fx(home: str, away: str, date: str) -> RealFixture:
    return RealFixture(home=home, away=away, date=date, match_id=f"{home}-{away}-{date}", competition_id=None)


def _round_robin_round(teams, week_offset_days, start_date="20240901"):
    """One synthetic "round" - every team in `teams` appears exactly once,
    paired off sequentially - played on `start_date` + `week_offset_days`
    real days."""
    import datetime

    base = datetime.date(int(start_date[:4]), int(start_date[4:6]), int(start_date[6:8]))
    d = (base + datetime.timedelta(days=week_offset_days)).strftime("%Y%m%d")
    fixtures = []
    for i in range(0, len(teams), 2):
        fixtures.append(_fx(teams[i], teams[i + 1], d))
    return fixtures


def test_group_fixtures_into_rounds_splits_on_real_date_gaps():
    teams = ["A", "B", "C", "D"]
    week1 = _round_robin_round(teams, 0)
    week2 = _round_robin_round(teams, 7)  # a week later - clearly a new round
    rounds = _group_fixtures_into_rounds(week1 + week2)
    assert len(rounds) == 2
    assert len(rounds[0]) == 2 and len(rounds[1]) == 2


def test_group_fixtures_into_rounds_keeps_a_real_weekend_as_one_round():
    # A real round-robin round is often spread Fri/Sat/Sun (<=2 real days
    # apart) - that should stay a SINGLE round, not split into several.
    fixtures = [_fx("A", "B", "20240906"), _fx("C", "D", "20240907"), _fx("E", "F", "20240908")]
    rounds = _group_fixtures_into_rounds(fixtures)
    assert len(rounds) == 1
    assert len(rounds[0]) == 3


def test_split_detects_premiership_style_top4_semifinal_final():
    teams = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"]
    regular = []
    for week in range(18):
        regular += _round_robin_round(teams, week * 7)
    playoffs = (
        _round_robin_round(["A", "D", "B", "C"], 18 * 7 + 14)  # semi-final: 2 matches
        + _round_robin_round(["A", "B"], 18 * 7 + 21)  # final: 1 match
    )
    regular_out, playoff_rounds = split_regular_season_and_playoffs(regular + playoffs)
    assert len(regular_out) == len(regular)
    assert [len(r) for r in playoff_rounds] == [2, 1]


def test_split_detects_top14_style_top6_barrage_semifinal_final():
    teams = [f"T{i}" for i in range(14)]
    regular = []
    for week in range(24):
        regular += _round_robin_round(teams, week * 7)
    barrage = _round_robin_round(["T3", "T6", "T4", "T5"], 24 * 7 + 7)  # 2 matches
    semi = _round_robin_round(["T1", "T4", "T2", "T5"], 24 * 7 + 14)  # 2 matches
    final = _round_robin_round(["T1", "T2"], 24 * 7 + 21)  # 1 match
    regular_out, playoff_rounds = split_regular_season_and_playoffs(regular + barrage + semi + final)
    assert len(regular_out) == len(regular)
    assert [len(r) for r in playoff_rounds] == [2, 2, 1]


def test_split_detects_urc_style_top8_quarterfinal_semifinal_final():
    teams = [f"U{i}" for i in range(16)]
    regular = []
    for week in range(18):
        regular += _round_robin_round(teams, week * 7)
    quarter = _round_robin_round([f"U{i}" for i in range(8)], 18 * 7 + 7)  # 4 matches
    semi = _round_robin_round(["U0", "U3", "U1", "U2"], 18 * 7 + 14)  # 2 matches
    final = _round_robin_round(["U0", "U1"], 18 * 7 + 21)  # 1 match
    regular_out, playoff_rounds = split_regular_season_and_playoffs(regular + quarter + semi + final)
    assert len(regular_out) == len(regular)
    assert [len(r) for r in playoff_rounds] == [4, 2, 1]


def test_split_returns_no_playoffs_when_season_has_not_reached_them_yet():
    teams = ["A", "B", "C", "D"]
    regular = []
    for week in range(5):
        regular += _round_robin_round(teams, week * 7)
    regular_out, playoff_rounds = split_regular_season_and_playoffs(regular)
    assert regular_out == regular
    assert playoff_rounds == []


def test_split_handles_empty_fixture_list():
    assert split_regular_season_and_playoffs([]) == ([], [])
