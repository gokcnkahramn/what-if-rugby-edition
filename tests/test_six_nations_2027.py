from rugby_sim.data.sources.six_nations_2027 import (
    CODE_TO_NATION,
    fetch_six_nations_2027_fixtures,
    parse_fixtures,
)
from rugby_sim.data.sources.wikipedia_squad import fetch_wikitext
from rugby_sim.tournament.named_tournaments import TOURNAMENTS
from rugby_sim.tournament.real_fixtures import load_real_fixtures


def test_parse_fixtures_real_wikitext():
    # Same convention as test_nations_championship_2026.py: parse against
    # the real (live-or-disk-cached) wikitext rather than a hand-typed
    # fixture, since this module's whole job is staying honest about what
    # the live page actually says.
    wikitext = fetch_wikitext("2027 Six Nations Championship")
    assert wikitext, "expected to fetch the 2027 Six Nations Championship wikitext (live or disk-cached)"

    fixtures = parse_fixtures(wikitext)
    assert len(fixtures) == 15  # 5 rounds of 3 matches each

    rounds = sorted({f.round_no for f in fixtures})
    assert rounds == [1, 2, 3, 4, 5]

    # Season hasn't been played yet - no real result should come through as
    # "played" (this would be a bug fabricating results that don't exist).
    assert all(not f.played for f in fixtures)

    # Spot-check the known Round 1 fixtures.
    r1 = {(f.home, f.away) for f in fixtures if f.round_no == 1}
    assert r1 == {("Ireland", "England"), ("Scotland", "Italy"), ("France", "Wales")}

    names = {f.home for f in fixtures} | {f.away for f in fixtures}
    assert names == set(CODE_TO_NATION.values())
    assert names == TOURNAMENTS["six_nations"].teams


def test_fetch_six_nations_2027_fixtures_matches_parse_fixtures():
    wikitext = fetch_wikitext("2027 Six Nations Championship")
    assert wikitext
    assert fetch_six_nations_2027_fixtures() == parse_fixtures(wikitext)


def test_load_real_fixtures_falls_back_to_wikipedia_for_2027():
    fixtures = load_real_fixtures("six_nations", "2027")
    assert len(fixtures) == 15
    dates = [f.date for f in fixtures]
    assert dates == sorted(dates)
    assert all(f.competition_id == "six_nations_2027_wikipedia" for f in fixtures)


def test_run_real_six_nations_2027_end_to_end():
    from rugby_sim.data.sources.pool_builder import build_season_pool
    from rugby_sim.data.sources.union_registry import ALL_TEAM_IDS
    from rugby_sim.tournament.tournament import Tournament

    code_by_nation = {nation: code for code, (_, _, nation) in ALL_TEAM_IDS.items()}
    squads = {}
    for nation in TOURNAMENTS["six_nations"].teams:
        code = code_by_nation.get(nation)
        squads[nation] = build_season_pool(code, 2027) if code else []

    tournament = Tournament(squads=squads)
    report = tournament.run_real("six_nations", season="2027", seed=7)

    assert len(report.results) == 15
    assert report.standings is not None
    played_teams = {r.home.name for r in report.results} | {r.away.name for r in report.results}
    assert played_teams == TOURNAMENTS["six_nations"].teams
