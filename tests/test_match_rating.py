"""The match rating: what a player did in this match, never how good he is."""

from statistics import mean

import pytest

from rugby_sim.engine import MatchEngine
from rugby_sim.engine.results import PlayerMatchStats
from rugby_sim.engine.rules.match_rating import ORDINARY
from rugby_sim.engine.rules.workload import WORKLOAD
from rugby_sim.models.position import Position

from squads import make_squad


def rating(position=Position.LOCK_1, share=1.0, player=None, **more):
    """Of somebody who does `share` of an ordinary match, and `more`."""
    work = {name: value * share for name, value in WORKLOAD[position]._asdict().items()}
    extra = {name: work.get(name, 0) + value for name, value in more.items()}
    return PlayerMatchStats(player=player, team="Home", position=position, minutes=80 * share, **{**work, **extra}).rating10


@pytest.mark.parametrize("position", Position)
def test_an_ordinary_match_gets_the_same_rating_in_every_position(position):
    assert rating(position) == pytest.approx(ORDINARY)


def test_a_replacement_is_not_judged_by_eighty_minutes():
    assert rating(share=0.25) == pytest.approx(ORDINARY)


def test_ability_does_not_count():
    good, poor = (make_squad("Home", 1, level).lineup.starters[Position.LOCK_1].player for level in (90, 40))
    assert rating(player=good, tackles_made=4) == rating(player=poor, tackles_made=4)


@pytest.mark.parametrize("deed", ["tackles_made", "turnovers_won", "carries", "metres_gained", "defenders_beaten", "tries",
                                  "conversions", "penalty_goals", "drop_goals", "team_score_diff"])
def test_what_helps_the_side_lifts_it(deed):
    assert rating(**{deed: 2}) > rating()


@pytest.mark.parametrize("mistake", ["tackles_missed", "knock_ons", "penalties_conceded", "goal_kicks_missed", "yellow_cards",
                                     "red_cards"])
def test_a_mistake_lowers_it(mistake):
    assert rating(**{mistake: 1}) < rating()


def test_it_stays_between_one_and_ten():
    assert rating(tries=9, tackles_made=40) == 10
    assert rating(red_cards=1, tackles_missed=30, knock_ons=10) == 1


def test_ratings_of_whole_matches():
    results = [MatchEngine(make_squad("Home", 1), make_squad("Away", 2), seed=seed).run() for seed in range(30)]
    everybody = [ps.rating10 for r in results for ps in r.player_stats if ps.minutes >= 50]
    best = [max(r.player_stats, key=lambda ps: ps.rating10) for r in results]
    assert 6.2 < mean(everybody) < 6.9
    assert 8.0 < mean(ps.rating10 for ps in best) < 9.4
    assert [r.player_of_the_match for r in results] == [ps.player for ps in best]
    assert len({ps.position for ps in best}) >= 6  # nobody has it by right
