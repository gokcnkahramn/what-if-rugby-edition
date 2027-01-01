"""What a page is told about a competition that isn't covered by playing one."""

import random

import pytest

from rugby_sim.competition_json import competition_json, short_stage
from rugby_sim.models.position import Position
from rugby_sim.tournament.availability import TournamentAvailability
from rugby_sim.tournament.home_grown import HomeGrownAverage
from rugby_sim.tournament.rankings import TeamRankingTracker
from rugby_sim.tournament.report import TournamentReport
from tests.squads import empty_result, make_player


def _told(*results, **report) -> dict:
    availability = TournamentAvailability()
    for result in results:
        availability.record_match(result)
    return competition_json("Cup", TournamentReport("Cup", results=list(results), **report), availability, TeamRankingTracker())


@pytest.mark.parametrize("stage, short", [
    ("Six Nations Championship - Round 2 of 5", "Round 2 of 5"), ("round-of-16", "Round of 16"),
    ("quarter-final", "Quarter-final"), ("Pool stage", "Pool stage"), ("", ""),
])
def test_a_stage_without_the_name_of_its_competition(stage, short):
    assert short_stage(stage) == short


def test_an_injury_says_how_long_he_is_still_out():
    player = make_player("A Player", Position.HOOKER, random.Random(1))
    hurt = {"player": player.name, "team": "Red", "minute": 31, "type": "ankle sprain", "severity": "serious", "layoff_matches": 3}
    first, second = empty_result("Red", "Green", injured_players=[("Red", player)], injury_details=[hurt]), empty_result("Blue", "Red")
    [line] = _told(first, second)["injuries"]
    line.pop("match")
    assert line == {"player": "A Player", "team": "Red", "against": "Green", "minute": 31, "kind": "ankle sprain",
                    "severity": "serious", "missed": 3, "matches_left": 2}


def test_who_is_hurt_again_is_out_for_the_last_reason_only():
    player = make_player("A Player", Position.HOOKER, random.Random(1))
    hurt = {"player": player.name, "team": "Red", "minute": 31, "type": "ankle sprain", "severity": "minor", "layoff_matches": 1}
    sent_off = {"player": player.name, "team": "Red", "minute": 50, "card": "red"}
    told = _told(
        empty_result("Red", "Green", injured_players=[("Red", player)], injury_details=[hurt]), empty_result("Blue", "Red"),
        empty_result("Red", "Blue", injured_players=[("Red", player)], injury_details=[hurt]), empty_result("Green", "Red"),
        empty_result("Red", "Green", carded_players=[("Red", player, "red")], card_details=[sent_off]))
    assert [line["matches_left"] for line in told["injuries"]] == [0, 0] and [line["matches_left"] for line in told["cards"]] == [1]


def test_how_many_home_grown_players_a_club_names():
    row = HomeGrownAverage("Red", "top14", "JIFF", 26, 14.2, 16.0, False, 2, "points_deduction")
    assert _told(qualification_report={"Red": row})["quota"] == [{
        "club": "Red", "flag": "JIFF", "average": 14.2, "threshold": 16.0, "matches_counted": 26, "compliant": False,
        "penalty_points": 2, "penalty_kind": "points_deduction",
    }]


def test_before_the_first_match_there_is_nothing_to_tell():
    told = _told()
    assert (told["champion"], told["stage"], told["standings"], told["pools"], told["best_player"]) == (None,) * 5
    assert told["results"] == told["bracket"] == told["scorers"] == told["best_team"] == told["ranking"] == []
