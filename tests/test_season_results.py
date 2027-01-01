"""Every match of a season counts once, and layoffs last as long as they say."""

import random

import pytest

from rugby_sim.models.position import Position
from rugby_sim.tournament.availability import TournamentAvailability
from tests.small_season import MATCHES_PER_BLOCK, new_season, play_to_the_end, small_world, start
from tests.squads import empty_result, make_player


@pytest.fixture(autouse=True)
def _small_world(monkeypatch):
    small_world(monkeypatch)


def test_every_match_of_every_block_is_counted_once():
    session = new_season(blocks=2)
    start(session)
    play_to_the_end(session)

    assert len(session.all_results) == 2 * MATCHES_PER_BLOCK
    assert len({id(r) for r in session.all_results}) == len(session.all_results)
    assert all(part.report.results == part.results and len(part.results) == MATCHES_PER_BLOCK for part in session.parts)


def test_competitions_of_the_same_weeks_take_turns():
    session = new_season(blocks=2)
    start(session)
    play_to_the_end(session)

    days = [result.date for result in session.all_results]
    assert days == sorted(days)
    first, second = ([result.date for result in part.results] for part in session.parts)
    assert first == second


@pytest.fixture
def player():
    return make_player("A Player", Position.HOOKER, random.Random(1))


def test_a_layoff_only_gets_shorter_when_the_players_own_team_plays(player):
    availability = TournamentAvailability()
    availability.record_match(empty_result(
        "Ours", "Theirs", injured_players=[("Ours", player)], injury_details=[{"layoff_matches": 2}],
    ))

    for _ in range(5):
        availability.record_match(empty_result("Third", "Fourth"))
    assert availability.matches_remaining("Ours", player) == 2

    availability.record_match(empty_result("Ours", "Third"))
    assert availability.matches_remaining("Ours", player) == 1


def test_a_suspended_player_misses_the_next_match_even_if_others_play_first(player):
    availability = TournamentAvailability()
    availability.record_match(empty_result("Ours", "Theirs", carded_players=[("Ours", player, "red")]))
    availability.record_match(empty_result("Theirs", "Third"))

    assert availability.is_sidelined("Ours", player)


def test_a_player_read_from_file_again_is_still_the_same_person(player):
    availability = TournamentAvailability()
    availability.record_match(empty_result("Ours", "Theirs", carded_players=[("Ours", player, "red")]))

    same_person = make_player("A  Pl\u00e1yer", Position.HOOKER, random.Random(2))
    assert availability.is_sidelined("Ours", same_person)
