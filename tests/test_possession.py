"""How play goes on between two possessions of the Old Engine: a kick-off
after points, the ball to whoever won it."""

import pytest

from rugby_sim.engine import MatchEngine
from rugby_sim.engine.rules.zones import Side, Zone

from squads import make_squad


@pytest.fixture
def engine():
    engine = MatchEngine(make_squad("Home", 1), make_squad("Away", 2), seed=3)
    engine.start()
    return engine


@pytest.mark.parametrize("scorer, line, own_22", [
    ("home", Zone.AWAY_TRYLINE, Zone.HOME_22), ("away", Zone.HOME_TRYLINE, Zone.AWAY_22),
])
def test_points_are_followed_by_a_kick_off(engine, scorer, line, own_22):
    starts = set()
    for _ in range(60):
        engine._zone, engine._side = line, Side.LEFT
        setattr(engine.result, f"score_{scorer}", getattr(engine.result, f"score_{scorer}") + 7)
        engine._after_the_drive(engine.away if scorer == "home" else engine.home, "try")
        attacking, _ = engine._pick_attacking_team()
        starts.add((attacking is getattr(engine, scorer), engine._zone, engine._side))
    assert starts == {(True, own_22, Side.MIDDLE), (False, Zone.MIDFIELD, Side.MIDDLE)}


@pytest.mark.parametrize("outcome, origin", [
    ("turnover", "open"), ("error", "scrum"), ("loose_ball", "open"), ("charge_down", "open"),
])
def test_a_lost_ball_belongs_to_the_other_side(engine, outcome, origin):
    for _ in range(20):
        engine._after_the_drive(engine.away, outcome)
        assert engine._pick_attacking_team()[0] is engine.away
        assert engine._drive_origin() == origin


def test_a_kick_to_the_corner_wins_ground_and_the_throw(engine):
    engine._zone = Zone.MIDFIELD
    engine._apply_penalty_decision(engine.home, "midfield", "touch")
    assert engine._zone is Zone.AWAY_22
    assert engine._pick_attacking_team()[0] is engine.home
    assert engine._drive_origin() == "lineout"


def test_the_second_half_starts_in_the_middle(engine):
    engine._zone, engine._minute = Zone.AWAY_TRYLINE, 40
    engine._maybe_announce_half_time()
    assert engine._zone is Zone.MIDFIELD


def test_scoring_does_not_make_the_next_try_easier():
    """The ball used to stay on the try line: more than one drive in five after
    a score was the next score of the same side."""
    drives = again = 0
    for seed in range(40):
        engine = MatchEngine(make_squad("Home", 1), make_squad("Away", 1), seed=seed)
        engine.start()
        scorer = None
        while not engine.is_finished():
            before = (engine.result.score_home, engine.result.score_away)
            engine._advance_one_drive()
            after = (engine.result.score_home, engine.result.score_away)
            scorer_now = None if after == before else "home" if after[0] > before[0] else "away"
            drives += scorer is not None
            again += scorer is not None and scorer_now == scorer
            scorer = scorer_now
    assert again / drives < 0.15
