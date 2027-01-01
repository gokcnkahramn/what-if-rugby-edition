"""Drop goals, in both engines: a last resort, unless the manager likes them."""

import pytest

from rugby_sim.engine import MatchEngine
from rugby_sim.engine.rules.goal_kicks import drops_it_over, tries_a_drop_goal
from rugby_sim.engine.spatial import kicking
from rugby_sim.engine.spatial.constants import MIDDLE_Y
from rugby_sim.engine.spatial.pitch import x_at
from rugby_sim.models.position import Position
from tests.spatial_moments import agent, carries_it, kicked_off, play_until, told
from tests.squads import make_squad

LIKED = {"kick_style": "drop_goal"}


# -- the rule ------------------------------------------------------------------------------

@pytest.mark.parametrize("minute, lead, needed", [
    (75, 0, True), (75, -3, True), (75, -4, False), (75, 1, False), (60, -3, False),
])
def test_a_side_needs_one_late_in_a_match_that_three_points_level_or_win(minute, lead, needed):
    now, any_time = tries_a_drop_goal(minute, lead, liked=False), tries_a_drop_goal(20, 0, liked=False)
    assert (now > 20 * any_time) if needed else now == any_time


def test_a_manager_can_like_them():
    assert tries_a_drop_goal(20, 10, liked=True) > 20 * tries_a_drop_goal(20, 10, liked=False)


def test_a_good_kicker_gets_more_of_them_over():
    assert 0 < drops_it_over(20) < drops_it_over(60) < drops_it_over(90) < 1


# -- the Old Engine ------------------------------------------------------------------------

@pytest.fixture(scope="module")
def results():
    """Of the same matches, without and with a home manager who likes drop goals."""
    def played(seed, tactics):
        return MatchEngine(make_squad("Home", 1), make_squad("Away", 2), seed=seed, tactics={"Home": tactics}).run()

    return [[played(seed, tactics) for seed in range(60)] for tactics in (None, LIKED)]


def _tries_at_one(results, team="Home"):
    return sum(e.kind in ("drop_goal", "drop_goal_missed") and e.team == team for r in results for e in r.events)


def test_they_are_rare_unless_the_manager_likes_them(results):
    ordinary, liked = results
    assert _tries_at_one(ordinary) + _tries_at_one(ordinary, "Away") < 20
    assert _tries_at_one(liked) > 25 and _tries_at_one(liked, "Away") < 15


def test_a_drop_goal_is_three_points_for_the_kicker_and_his_side(results):
    result = next(r for r in results[1] if any(e.kind == "drop_goal" for e in r.events))
    index, event = next((i, e) for i, e in enumerate(result.events) if e.kind == "drop_goal")
    before = result.events[index - 1]
    gained = (event.score_home - before.score_home, event.score_away - before.score_away)
    assert gained == ((3, 0) if event.team == "Home" else (0, 3))
    [kicker] = [ps for ps in result.player_stats if (ps.team, ps.player.name) == (event.team, event.player)]
    assert kicker.drop_goals >= 1 and result.stats[event.team].drop_goals >= 1


# -- the Spatial Engine ----------------------------------------------------------------------

def _kicks_from(sim, metres: float, y: float = MIDDLE_Y, rucks: int = 400) -> int:
    ball = x_at("home", metres), y
    return sum(kicking.at_a_ruck(sim, "home", ball) == "drop_goal" for _ in range(rucks))


def test_only_with_the_posts_in_front_of_them():
    sim = kicked_off(home_tactics=LIKED)
    assert _kicks_from(sim, 80) > 5
    assert _kicks_from(sim, 50) == _kicks_from(sim, 97) == 0
    assert _kicks_from(sim, 85, y=4.0) == 0, "far too wide"
    assert _kicks_from(kicked_off(), 80) <= 5, "nobody has asked for it"


def _drops_one_at_goal(sim, over: bool, monkeypatch) -> None:
    sim.state.score.update(home=10, away=12)
    carries_it(sim, "home", Position.FLY_HALF, 78, y=MIDDLE_Y)
    kicker = agent(sim, "home", Position.FLY_HALF)
    monkeypatch.setattr("rugby_sim.engine.spatial.scoring.drops_it_over", lambda skill: float(over))
    kicking.kick(sim, kicker, "drop_goal")
    play_until(sim, lambda: "drop_goal" in told(sim) or "drop_goal_missed" in told(sim), 10)


def test_one_that_goes_over_counts_three_points_and_the_other_side_kicks_off(monkeypatch):
    sim = kicked_off()
    _drops_one_at_goal(sim, True, monkeypatch)
    assert sim.state.score == {"home": 13, "away": 12}
    [kicker] = [ps for ps in sim.box.players() if ps.drop_goals]
    assert kicker.team == "Home" and kicker.position is Position.FLY_HALF
    assert sim.box.teams["home"].drop_goals == 1
    assert sim.phase.then.by == "away"


def test_one_that_misses_comes_back_from_the_22(monkeypatch):
    sim = kicked_off()
    _drops_one_at_goal(sim, False, monkeypatch)
    assert sim.state.score == {"home": 10, "away": 12}
    assert sim.box.teams["home"].drop_goals == 0
    assert sim.phase.then.by == "away"


def test_a_side_with_no_fly_half_near_the_ball_plays_on():
    sim = kicked_off()
    hooker = carries_it(sim, "home", Position.HOOKER, 80)
    assert kicking.as_a_play(sim, hooker, "drop_goal") is None
