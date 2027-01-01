"""The world ranking moves by World Rugby's own rule."""

import pytest

from rugby_sim.data import ENGLAND_SAMPLE
from rugby_sim.models import Lineup, Position, Team
from rugby_sim.tournament import Tournament
from rugby_sim.tournament.fixtures import NextMatch
from rugby_sim.tournament.rankings import (
    DEFAULT_RATING, HISTORICAL_NEUTRAL_RATING, WR_RANKING_SEED, TeamRankingTracker, points_exchanged,
)


@pytest.mark.parametrize("rating, other, score, at_home, points", [
    (80, 80, (20, 10), 0, 1.0),  # two equal teams on neutral ground
    (80, 80, (20, 10), 1, 0.7),  # whoever is at home is taken for three points better
    (80, 80, (20, 10), -1, 1.3),
    (80, 80, (10, 20), 1, -1.3),
    (80, 80, (15, 15), 1, -0.3),
    (80, 80, (15, 15), 0, 0.0),
    (85, 80, (20, 10), 0, 0.5),  # the better one wins little
    (80, 85, (20, 10), 0, 1.5),  # and loses a lot
    (92, 62, (40, 30), 0, 0.0),  # ten points ahead is as good as thirty
    (92, 62, (20, 21), 0, -2.0),
    (80, 80, (25, 10), 0, 1.0),  # fifteen points aren't a clear victory yet
    (80, 80, (26, 10), 0, 1.5),
])
def test_the_rule_of_world_rugby(rating, other, score, at_home, points):
    assert points_exchanged(rating, other, *score, at_home) == pytest.approx(points)
    assert points_exchanged(other, rating, *reversed(score), -at_home) == pytest.approx(-points)
    assert points_exchanged(rating, other, *score, at_home, is_world_cup=True) == pytest.approx(2 * points)


def test_a_competition_of_today_starts_with_the_real_points_and_one_of_the_past_level():
    today, past = TeamRankingTracker(), TeamRankingTracker(use_real_seed=False)
    assert today.rating("New Zealand") == WR_RANKING_SEED["New Zealand"] > DEFAULT_RATING
    assert today.rating("A Made Up Invitational XV") == DEFAULT_RATING
    assert past.rating("New Zealand") == past.rating("Italy") == HISTORICAL_NEUTRAL_RATING


def test_what_one_side_wins_the_other_one_loses_and_it_adds_up():
    ranking = TeamRankingTracker()
    wales, fiji = ranking.rating("Wales"), ranking.rating("Fiji")
    ranking.record_result("Wales", "Fiji", 30, 10)
    once = ranking.rating("Wales")
    ranking.record_result("Wales", "Fiji", 30, 10)
    assert wales < once < ranking.rating("Wales")
    assert ranking.rating("Wales") + ranking.rating("Fiji") == pytest.approx(wales + fiji)


def test_nobody_gets_beyond_the_best_by_beating_everybody():
    """A long season without a defeat: New Zealand stays below the hundred points of the scale."""
    ranking = TeamRankingTracker()
    others = [name for name in WR_RANKING_SEED if name != "New Zealand"]
    for _ in range(3):
        for other in others:
            ranking.record_result("New Zealand", other, 40, 10, at_home="New Zealand")
    assert WR_RANKING_SEED["New Zealand"] < ranking.rating("New Zealand") < 100


def _team(name):
    lineup = Lineup()
    for player in ENGLAND_SAMPLE:
        lineup.set_starter(player.natural_position, player)
    lineup.captain = lineup.starters[Position.FLY_HALF].player
    return Team(name=name, short_code=name[:3].upper(), lineup=lineup)


@pytest.mark.parametrize("at_home, side", [(None, 0), ("Alpha", 1), ("Beta", -1)])
def test_a_match_moves_the_ranking_and_it_counts_who_is_at_home(at_home, side):
    tournament = Tournament(teams={name: _team(name) for name in ("Alpha", "Beta")})
    before = tournament.rankings.rating("Alpha")
    result = tournament.play_match(NextMatch("Alpha", "Beta", seed=1, home_advantage_for=at_home))
    expected = points_exchanged(before, before, result.score_home, result.score_away, side)
    assert tournament.rankings.rating("Alpha") == pytest.approx(before + expected)
