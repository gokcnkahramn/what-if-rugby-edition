"""What is played in a year, and that every match of it comes on its day. The fixture lists
are the real ones, the matches are only dice."""

import pytest

from rugby_sim.career.career import Career
from rugby_sim.tournament.club_leagues import CUP_POOLS
from rugby_sim.tournament.dates import days_between
from rugby_sim.tournament.season import SeasonSession, known_matches, run_season
from rugby_sim.tournament.season_plan import LAST_YEAR, plan_for_a_club, plan_for_a_nation
from tests.dice_engine import throw_dice
from tests.small_season import make_pool


def _play(plan, year, kind):
    """A whole season, without a team of mine."""
    squads = {name: make_pool(name) for block in plan for name in block.team_names}
    session = SeasonSession(nation_code="", year=year, blocks=plan, career=Career(), team_kind=kind, seed=5)
    run_season(session, [{name: squads[name] for name in block.team_names} for block in plan], pause_hook=None)
    assert session.finished and not any(part.tournament.to_come for part in session.parts)
    return session


def _keys(plan):
    return [block.key for block in plan]


def _opponents(block):
    return sorted((one.home, one.away) for one in block.fixtures)


@pytest.mark.parametrize("kind, code, year", [("nation", "IRE", 2023), ("nation", "JPN", 2027), ("club", "BAT", 2026), ("club", "CRU", 2025)])
def test_all_competitions_of_a_year_go_by_date_and_end_with_a_winner(monkeypatch, kind, code, year):
    throw_dice(monkeypatch)
    session = _play((plan_for_a_nation if kind == "nation" else plan_for_a_club)(code, year), year, kind)

    days = [result.date for result in session.all_results]
    assert days == sorted(days) and all(days)
    for part in session.parts:
        assert part.report.champion or part.report.standings, part.block.key
        for before, after in zip(part.report.bracket, part.report.bracket[1:]):
            assert days_between(before.results[-1].date, after.results[0].date) >= 5
        if part.report.bracket:
            assert part.report.bracket[-1].results[0].winner.name == part.report.champion


def test_all_pools_of_a_world_cup_play_in_the_same_weeks(monkeypatch):
    throw_dice(monkeypatch)
    world_cup = [block for block in plan_for_a_nation("WAL", 2027) if block.kind == "world_cup_2027"]
    [part] = _play(world_cup, 2027, "nation").parts

    first_matchday = [name for result in part.results[:12] for name in (result.home.name, result.away.name)]
    assert sorted(first_matchday) == sorted(world_cup[0].team_names)
    assert part.results[0].date == "20271001" and part.results[-1].date == "20271113"


def test_the_matches_of_the_world_cup_are_no_test_matches_too():
    plan = {block.key: block for block in plan_for_a_nation("FRA", 2023)}
    assert "2023" in plan and "nations_championship" not in plan
    assert not [one for one in plan["international_test_matches"].fixtures if "20230908" <= one.date <= "20231028"]
    assert len(plan["rugby_championship"].fixtures) == 6


def test_a_match_listed_on_two_days_is_played_once():
    championship = next(block for block in plan_for_a_nation("ARG", 2024) if block.key == "rugby_championship")
    assert len(championship.fixtures) == 12
    tests = next(block for block in plan_for_a_nation("ARG", 2024) if block.key == "international_test_matches")
    assert not [one for one in tests.fixtures if {one.home, one.away} == {"Argentina", "Australia"}]


def test_every_year_of_a_nation_up_to_the_last_has_a_six_nations_and_its_own_kind_of_cup():
    plans = {year: _keys(plan_for_a_nation("ENG", year)) for year in range(2026, LAST_YEAR + 1)}
    assert all("six_nations" in plan for plan in plans.values())
    assert [year for year, plan in plans.items() if "2027" in plan] == [2027]
    assert "rugby_championship" in plans[2028] and "pacific_nations_cup" not in plans[2027]


def test_a_year_without_a_list_of_its_own_changes_ends_and_keeps_the_weekdays():
    [this_year, *_], [next_year, *_] = plan_for_a_club("BAT", 2026), plan_for_a_club("BAT", 2027)
    assert _opponents(next_year) == sorted((away, home) for home, away in _opponents(this_year))
    assert all(days_between(a.date, b.date) in (364, 371) for a, b in zip(this_year.fixtures, next_year.fixtures))


def test_the_best_of_the_league_play_in_the_champions_cup_next_year():
    [_league, cup] = plan_for_a_club("BAT", 2026)
    english = [team for teams in CUP_POOLS["champions_cup"]["2025"].values() for team in teams if team in _league.team_names]
    out = sorted(set(_league.team_names) - set(english))
    table = out + english  # the two that weren't in it have become first and second

    [_league, now] = plan_for_a_club("BAT", 2026, last_table=table) if "Bath Rugby" in table[:8] else [_league, cup]
    assert set(out) <= set(now.team_names)
    assert len(now.team_names) == len(cup.team_names) == 24
    lost = next(team for team in english if team not in now.team_names)
    from rugby_sim.data.sources.club_registry import CLUBS_BY_CODE
    code = next(club.code for club in CLUBS_BY_CODE.values() if club.name == lost)
    assert _keys(plan_for_a_club(code, 2026, last_table=table)) == ["premiership", "challenge_cup"]


def test_who_only_drops_into_the_challenge_cup_has_no_place_in_its_pools():
    assert _keys(plan_for_a_club("BAT", 2024)) == ["premiership", "champions_cup"]


def test_what_is_known_of_a_competition_before_it_begins():
    """Everything but the knockout stage, each match on its day."""
    [league, cup] = plan_for_a_club("TLS", 2025)
    for block, matches in ((league, 26), (cup, 4)):
        known = [one for one in known_matches(block, 2025) if "Stade Toulousain" in (one.home, one.away)]
        assert len(known) == matches and all(one.date for one in known)
    [world_cup] = [block for block in plan_for_a_nation("ITA", 2027) if "World Cup" in block.display_name]
    assert len([one for one in known_matches(world_cup, 2027) if "Italy" in (one.home, one.away)]) == 3


def test_a_club_that_has_come_up_has_the_place_of_the_one_that_went_down():
    """In 2026, for which the lists of the Pro D2 and of the Challenge Cup are those of 2025."""
    assert [block.key for block in plan_for_a_club("VAN", 2026)] == ["top14", "challenge_cup"]
    assert [block.key for block in plan_for_a_club("MTP", 2026)] == ["pro_d2"]
