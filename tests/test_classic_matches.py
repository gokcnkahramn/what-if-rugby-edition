"""The classic matches: the catalog, its objectives, and who can be picked for both teams."""

import pytest

from rugby_sim.data.classics import CLASSIC_MATCHES, get_classic_match, group_by_tournament
from rugby_sim.data.classics.objectives import (
    no_cards, player_points_at_least, player_tries_at_least, team_drop_goals_at_least, team_tries_at_least,
    total_points_at_least, win, win_margin_at_least,
)
from rugby_sim.data.classics.squads import resolve_pools
from rugby_sim.engine.results import MatchResult, PlayerMatchStats, TeamMatchStats
from rugby_sim.models import Player, Position, Team
from rugby_sim.models.attributes import Attributes

KNOCKOUT = {
    "rwc_1995_final", "rwc_1995_sf", "rwc_1999_sf", "rwc_1999_sf_fra_nz", "rwc_2003_final", "rwc_2003_sf", "rwc_2007_qf",
    "rwc_2007_sf", "rwc_2011_qf", "rwc_2015_qf", "rwc_2019_sf", "rwc_2023_final", "rwc_2023_qf",
}


# -- the catalog --------------------------------------------------------------------------------

def test_every_tournament_has_its_matches_from_the_oldest_on():
    groups = group_by_tournament()
    assert {name: len(matches) for name, matches in groups.items()} == {"rwc": 20, "six_nations": 38, "rugby_championship": 32}
    for matches in groups.values():
        years = [match.year for match in matches]
        assert years == sorted(years)
    assert len({match.id for match in CLASSIC_MATCHES}) == len(CLASSIC_MATCHES) == 90


def test_every_year_before_2018_has_a_match():
    groups = group_by_tournament()
    assert [match.year for match in groups["six_nations"] if match.year < 2018] == list(range(1995, 2018))
    assert [match.year for match in groups["rugby_championship"] if match.year < 2018] == list(range(1997, 2018))


@pytest.mark.parametrize("match", CLASSIC_MATCHES, ids=lambda match: match.id)
def test_the_objectives_are_about_the_managed_side(match):
    tiers = [objective.tier for objective in match.objectives]
    assert (tiers.count("base"), tiers.count("bonus")) == (3, 2)
    managed = match.home_name if match.focus_team == "home" else match.away_name
    assert len({objective.key for objective in match.objectives}) == 5  # no star twice
    assert f"{managed} win by 1+ points" not in [objective.description for objective in match.objectives]  # nor for nothing
    assert [objective.key for objective in match.objectives if objective.key.startswith("win:")] == [f"win:{managed}"]


def test_only_knockout_matches_need_a_winner():
    assert {match.id for match in CLASSIC_MATCHES if match.must_have_winner} == KNOCKOUT


# -- the objectives -----------------------------------------------------------------------------

def _make_player(name: str, position: Position) -> Player:
    return Player(name=name, nation="Testland", natural_position=position, attributes=Attributes())


def _fake_result(score_home=20, score_away=10, drop_goals_home=0, tries_home=2,
                  yellow_home=0, red_home=0, injuries_home=0) -> MatchResult:
    home = Team(name="Home", short_code="HOM")
    away = Team(name="Away", short_code="AWY")
    result = MatchResult(home=home, away=away, score_home=score_home, score_away=score_away)
    result.stats["Home"] = TeamMatchStats(
        tries=tries_home, drop_goals=drop_goals_home,
        yellow_cards=yellow_home, red_cards=red_home, injuries=injuries_home,
    )
    result.stats["Away"] = TeamMatchStats(tries=1)
    wing = _make_player("Left Winger", Position.LEFT_WING)
    result.player_stats.append(PlayerMatchStats(player=wing, team="Home", tries=2, conversions=0, penalty_goals=0))
    return result


def test_win_checker():
    r = _fake_result(score_home=20, score_away=10)
    assert win("Home").check(r) is True
    assert win("Away").check(r) is False


def test_win_margin_checker():
    r = _fake_result(score_home=20, score_away=10)
    assert win_margin_at_least("Home", 5).check(r) is True
    assert win_margin_at_least("Home", 15).check(r) is False


def test_team_tries_checker():
    r = _fake_result(tries_home=4)
    assert team_tries_at_least("Home", 3).check(r) is True
    assert team_tries_at_least("Home", 10).check(r) is False


def test_team_drop_goals_checker():
    r = _fake_result(drop_goals_home=2)
    assert team_drop_goals_at_least("Home", 1).check(r) is True
    assert team_drop_goals_at_least("Home", 5).check(r) is False


def test_player_tries_checker():
    r = _fake_result()
    assert player_tries_at_least("Home", "Left Wing", 2).check(r) is True
    assert player_tries_at_least("Home", "Left Wing", 5).check(r) is False


def test_no_cards_checker():
    r_clean = _fake_result(yellow_home=0, red_home=0)
    r_carded = _fake_result(yellow_home=1, red_home=0)
    assert no_cards("Home").check(r_clean) is True
    assert no_cards("Home").check(r_carded) is False


def test_total_points_checker():
    r = _fake_result(score_home=20, score_away=10)
    assert total_points_at_least(25).check(r) is True
    assert total_points_at_least(40).check(r) is False


def test_player_points_checker():
    r = _fake_result()  # two tries
    assert player_points_at_least("Home", "Left Winger", 10).check(r) is True
    assert player_points_at_least("Home", "Left Wing", 11).check(r) is False
    assert player_points_at_least("Away", "Left Wing", 1).check(r) is False


# -- who can be picked --------------------------------------------------------------------------

@pytest.mark.slow
@pytest.mark.parametrize("match", [match for match in CLASSIC_MATCHES], ids=lambda match: match.id)
def test_both_squads_are_known(match):
    for pool, name in zip(resolve_pools(match), (match.home_name, match.away_name)):
        assert len(pool) >= 15 and {player.nation for player in pool} == {name}
        assert all(player.name and player.data_source for player in pool)


@pytest.mark.parametrize("match_id, side, name", [
    ("rugby_championship_tb_2000", 0, "Jonah Lomu"),
    ("rugby_championship_tb_2007", 0, "Dan Carter"),
    ("six_nations_tier_b_1999", 1, "Scott Gibbs"),
    ("six_nations_tier_b_2003", 1, "Jonny Wilkinson"),
    ("six_nations_tier_b_2009", 1, "Ronan O'Gara"),
    ("six_nations_tier_b_2014", 1, "Brian O'Driscoll"),
])
def test_who_really_played_can_be_picked(match_id, side, name):
    assert name in [player.name for player in resolve_pools(get_classic_match(match_id))[side]]
