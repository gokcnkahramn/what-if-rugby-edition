"""A player's day: some have a good one, some a bad one, most an ordinary one. It counts
for how well he does something, in both engines, and never for who is picked to do it."""

import random
from collections import Counter

import pytest

from rugby_sim.engine import MatchEngine
from rugby_sim.engine.rules.form import (
    MOMENTUM_RATING_DELTA, PLAYER_FORM_LEVELS, PLAYER_FORM_RATING_DELTA, PLAYER_FORM_WEIGHTS, Mood, roll_level,
)
from rugby_sim.engine.spatial import scoring
from tests.spatial_moments import make_match
from tests.squads import make_squad


# -- the rule ------------------------------------------------------------------------------

def test_most_have_an_ordinary_day():
    rng = random.Random(1)
    counts = Counter(roll_level(rng) for _ in range(6000))
    for level, weight in zip(PLAYER_FORM_LEVELS, PLAYER_FORM_WEIGHTS):
        assert counts[level] / 6000 == pytest.approx(weight / sum(PLAYER_FORM_WEIGHTS), abs=0.03)


@pytest.fixture
def mood():
    """Of one player, who has an ordinary day."""
    player = make_squad("Home", 1).lineup.captain
    mood = Mood()
    mood.arrives(player, random.Random(1))
    mood._form[id(player)], mood._momentum[id(player)] = 0, (0, 0.0)
    mood.player = player
    return mood


def test_a_step_of_form_is_worth_more_than_one_of_momentum(mood):
    mood._form[id(mood.player)] = 1
    assert mood.worth(mood.player, 0) == PLAYER_FORM_RATING_DELTA
    mood.move(id(mood.player), +1, 0)
    assert mood.worth(mood.player, 0) == PLAYER_FORM_RATING_DELTA + MOMENTUM_RATING_DELTA < 2 * PLAYER_FORM_RATING_DELTA


@pytest.mark.parametrize("step", [+1, -1])
def test_momentum_has_ends_and_wears_off_by_the_clock(mood, step):
    for _ in range(5):
        mood.move("Home", step, 1)
    assert mood.momentum("Home", 1) == 2 * step
    assert [mood.momentum("Home", minute) for minute in (9, 11, 21, 60)] == [2 * step, step, 0, 0]


@pytest.mark.parametrize("looks", [(), (12,), (3, 12, 19)])
def test_looking_at_the_momentum_changes_nothing(mood, looks):
    for minute in looks:
        mood.shown_momentum(mood.player, "Home", minute)
    mood.move("Home", +1, 21)
    assert [mood.momentum("Home", minute) for minute in (21, 30, 31)] == [1, 1, 0]


def test_the_smiley_shows_a_player_and_his_side_together(mood):
    mood.move(id(mood.player), +1, 0)
    mood.move("Home", +1, 0)
    assert mood.shown_momentum(mood.player, "Home", 0) == 2
    mood.move("Home", +1, 0)
    assert mood.shown_momentum(mood.player, "Home", 0) == 2, "the scale ends there"


# -- both engines --------------------------------------------------------------------------

def _old_engine() -> MatchEngine:
    engine = MatchEngine(make_squad("Home", 1), make_squad("Away", 2), seed=1)
    engine.start()
    return engine


def test_everybody_in_both_squads_has_a_day_the_bench_included():
    engine, sim = _old_engine(), make_match()
    for mood, teams in ((engine._mood, (engine.home, engine.away)), (sim.day._mood, (sim.home, sim.away))):
        squads = [player for team in teams for player in team.lineup.matchday_squad()]
        assert len(squads) == 46 and all(id(player) in mood._form for player in squads)


def test_a_kicker_on_a_good_day_makes_more_of_his_kicks():
    def made(level: int) -> int:
        engine = _old_engine()
        kicker = engine._best_kicker(engine.home)
        engine._mood._form[id(kicker)] = level
        for _ in range(400):
            engine._mood._momentum.clear()
            engine._on_the_day.clear()
            engine._convert(engine.home)
        return engine.result.stats["Home"].conversions

    assert made(+2) > made(-2) + 15

    sim = make_match()
    kicker, mark = sim.personnel.kicker("home"), (75.0, 35.0)
    chances = []
    for level in (-2, 0, +2):
        sim.day._mood._form[id(kicker.player)] = level
        chances.append(scoring.chance_of_a_goal(sim, kicker, mark))
    assert chances == sorted(chances) and chances[2] > chances[0] + 0.05


def test_a_whole_side_on_a_bad_day_is_worse_at_everything_it_does_together():
    engine, sim = _old_engine(), make_match()
    home = engine.home.lineup.starters.values()

    def together(level: int) -> tuple:
        for slot in home:
            engine._mood._form[id(slot.player)] = level
        for a in sim.state.playing("home"):
            sim.day._mood._form[id(a.player)] = level
        engine._on_the_day.clear()
        return engine._team_sub_rating(engine.home, "scrum"), sim.day.side_rating("home", "scrum")

    assert all(good > bad + 5 for good, bad in zip(together(+2), together(-2)))


def test_a_bad_day_doesnt_change_who_kicks():
    engine, sim = _old_engine(), make_match()
    kicker, agent = engine._best_kicker(engine.home), sim.personnel.kicker("home")
    engine._mood._form[id(kicker)] = sim.day._mood._form[id(agent.player)] = -2
    assert engine._best_kicker(engine.home) is kicker and sim.personnel.kicker("home") is agent
