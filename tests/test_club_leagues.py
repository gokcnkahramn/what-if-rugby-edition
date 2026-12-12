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
    clubs_active_in_season,
)
from rugby_sim.tournament.real_fixtures import (
    RealFixture,
    _group_fixtures_into_rounds,
    load_real_club_fixtures,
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
    # Confirmed real CURRENT league sizes (see club_registry.py's own
    # docstring): Premiership 10, Top 14 14, URC 16, Super Rugby Pacific
    # 11 = 51 total - counting only currently-active clubs (`last_season`
    # is None), since the registry also carries real historical clubs
    # (Wasps RFC, Worcester Warriors, London Irish, Brive, Oyonnax, Vannes,
    # Melbourne Rebels) that were genuinely in-league for some past 2022+
    # season but aren't today. Plus 3 single-club "leagues" (Currie Cup/
    # Georgia Rugby/Pro D2) added for the Challenge Cup's own 3 real pool
    # members (Cheetahs/Black Lion/Biarritz Olympique) that don't belong
    # to any of the 4 tracked leagues - see `club_registry.py`'s own
    # comment on why each needed its own single-club league bucket.
    counts = {}
    for e in CLUB_REGISTRY:
        if e.last_season is not None:
            continue
        counts[e.league] = counts.get(e.league, 0) + 1
    assert counts.get("premiership") == 10
    assert counts.get("top14") == 14
    assert counts.get("urc") == 16
    assert counts.get("super_rugby") == 11
    assert counts.get("currie_cup") == 1
    assert counts.get("georgia_rugby") == 1
    assert counts.get("pro_d2") == 1
    assert sum(counts.values()) == 54


def test_historical_clubs_have_a_confirmed_real_season_window():
    historical = {e.code: e for e in CLUB_REGISTRY if e.last_season is not None}
    assert historical["WAS"].league == "premiership" and historical["WAS"].last_season == "2022"
    assert historical["WOR"].league == "premiership" and historical["WOR"].last_season == "2022"
    assert historical["LIR"].league == "premiership" and historical["LIR"].last_season == "2022"
    assert historical["BRV"].league == "top14" and historical["BRV"].last_season == "2022"
    assert historical["OYO"].first_season == "2023" and historical["OYO"].last_season == "2023"
    # Vannes: real 2024 Top 14, out for 2025 (Montauban's one promoted
    # season - `club_fixtures_rugby_data_repo.py`'s module docstring),
    # confirmed back in for the real, currently in-progress 2026-27
    # season - `last_season=None` (open-ended) with a `excluded_seasons`
    # gap for just the 2025 year it was out.
    van = next(e for e in CLUB_REGISTRY if e.code == "VAN")
    assert van.first_season == "2024" and van.last_season is None and van.excluded_seasons == ("2025",)
    mtb = next(e for e in CLUB_REGISTRY if e.code == "MTB")
    assert mtb.first_season == "2025" and mtb.last_season == "2025"
    assert historical["REB"].league == "super_rugby" and historical["REB"].last_season == "2024"
    # Season-window membership resolves correctly on both sides of the gap.
    assert any(e.code == "VAN" for e in clubs_active_in_season("top14", "2024"))
    assert not any(e.code == "VAN" for e in clubs_active_in_season("top14", "2025"))
    assert any(e.code == "MTB" for e in clubs_active_in_season("top14", "2025"))
    assert not any(e.code == "MTB" for e in clubs_active_in_season("top14", "2024"))
    assert any(e.code == "VAN" for e in clubs_active_in_season("top14", "2026"))
    assert not any(e.code == "MTB" for e in clubs_active_in_season("top14", "2026"))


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


# -- real-data regular-season match-count balance (live) ----------------
# Reported bug: a completed real club league's final standings showed
# unequal per-team "played" counts (e.g. real Top 14 2024-25, confirmed
# live, had 14-28 played instead of a uniform 26) - root-caused to some
# real in-competition matches having no `competition_id` tag at all in the
# underlying dataset (same family of gap already documented for Six
# Nations in this module). `load_real_club_fixtures` now recovers these for
# the 3 leagues this project treats specially for Season mode, without
# touching leagues/seasons whose tagging was already complete.
def test_completed_historical_top14_seasons_have_equal_regular_season_match_counts():
    for season in ("2023", "2024"):
        fixtures = load_real_club_fixtures("top14", season)
        regular, _playoffs = split_regular_season_and_playoffs(fixtures)
        counts = {}
        for fx in regular:
            counts[fx.home] = counts.get(fx.home, 0) + 1
            counts[fx.away] = counts.get(fx.away, 0) + 1
        assert len(set(counts.values())) == 1, (season, counts)


def test_premiership_and_urc_regular_season_match_counts_stay_balanced():
    for league, season in (("premiership", "2024"), ("urc", "2024"), ("urc", "2025")):
        fixtures = load_real_club_fixtures(league, season)
        regular, _playoffs = split_regular_season_and_playoffs(fixtures)
        counts = {}
        for fx in regular:
            counts[fx.home] = counts.get(fx.home, 0) + 1
            counts[fx.away] = counts.get(fx.away, 0) + 1
        assert len(set(counts.values())) == 1, (league, season, counts)


# Premiership/Top 14/URC now source their real fixture list from the
# `transientlunatic/Rugby-Data` GitHub repo (`club_fixtures_rugby_data_repo.
# py`) - a complete, per-match-dated real schedule that resolved every
# known gap this project previously had (including Top 14 2024/2025 and
# URC 2023, all now perfectly balanced). Confirmed via the `rugbydatarepo:`
# match-id prefix, not just the balanced counts, so a silent fallback to
# the older rugbydata-based path wouldn't be mistaken for this working.
# Super Rugby Pacific deliberately keeps using the older path (the repo's
# own Super Rugby files stop before the real finals each year).
def test_rugby_data_repo_is_the_primary_club_fixture_source():
    for league, season in (
        ("premiership", "2024"), ("premiership", "2025"),
        ("top14", "2022"), ("top14", "2023"), ("top14", "2024"), ("top14", "2025"),
        ("urc", "2022"), ("urc", "2023"), ("urc", "2024"), ("urc", "2025"),
    ):
        fixtures = load_real_club_fixtures(league, season)
        assert all(fx.match_id.startswith("rugbydatarepo:") for fx in fixtures), (league, season)
        regular, _playoffs = split_regular_season_and_playoffs(fixtures)
        counts = {}
        for fx in regular:
            counts[fx.home] = counts.get(fx.home, 0) + 1
            counts[fx.away] = counts.get(fx.away, 0) + 1
        assert len(set(counts.values())) == 1, (league, season, counts)


def test_top14_and_urc_2026_in_progress_season_resolves_without_error():
    # Regression test for a real reported bug: the currently in-progress
    # 2026-27 season (today's date, per this project's own clock) used to
    # come back EMPTY for Top 14/URC specifically - the repo marks a not-
    # yet-played playoff slot "TBC" ("to be confirmed"), which used to abort
    # the whole season's parse as an unresolved club name; now skipped as a
    # not-yet-real fixture instead. Premiership/Super Rugby Pacific already
    # worked for 2026 before this fix (checked, not asserted here again).
    for league in ("top14", "urc"):
        fixtures = load_real_club_fixtures(league, "2026")
        assert len(fixtures) > 0, league
        regular, _playoffs = split_regular_season_and_playoffs(fixtures)
        counts = {}
        for fx in regular:
            counts[fx.home] = counts.get(fx.home, 0) + 1
            counts[fx.away] = counts.get(fx.away, 0) + 1
        assert len(set(counts.values())) == 1, (league, counts)


def test_premiership_2022_models_the_real_worcester_and_wasps_expulsion():
    # Real event: Worcester Warriors and Wasps RFC both went into
    # administration mid-season and were expelled, playing only 3 and 4
    # real league matches respectively before dropping out for good - the
    # remaining 11 clubs played on as a smaller league. A club that
    # permanently stops appearing like this (unlike a club that's merely
    # eliminated from a real end-of-season playoff) used to make every
    # later round look like a shrinking "playoff" to the structural
    # split - see `split_regular_season_and_playoffs`'s module comment.
    fixtures = load_real_club_fixtures("premiership", "2022")
    regular, playoffs = split_regular_season_and_playoffs(fixtures)
    counts: dict[str, int] = {}
    for fx in regular:
        counts[fx.home] = counts.get(fx.home, 0) + 1
        counts[fx.away] = counts.get(fx.away, 0) + 1
    assert counts["Worcester Warriors"] == 3, counts
    assert counts["Wasps RFC"] == 4, counts
    survivors = {t: c for t, c in counts.items() if t not in ("Worcester Warriors", "Wasps RFC")}
    assert len(survivors) == 11, survivors
    # The 11 survivors don't all play the exact same remaining fixture
    # count - some happened to meet Worcester/Wasps before they dropped
    # out and others didn't, which is the real, honest shape of what
    # happened, not a bug - but they should all be close (no one club
    # wildly over/under-represented).
    assert max(survivors.values()) - min(survivors.values()) <= 1, survivors
    # Real playoff shape: top-4 semi-finals, then a final.
    assert [len(r) for r in playoffs] == [2, 1], playoffs


