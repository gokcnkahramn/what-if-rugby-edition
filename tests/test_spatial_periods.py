"""Halves, extra time and the kicking competition in the Spatial Engine."""

import pytest

from rugby_sim.engine.spatial import kicking
from rugby_sim.engine.spatial.constants import FIELD_X_MAX, FIELD_Y_MAX
from rugby_sim.engine.spatial.periods import EXTRA_TIME, EXTRA_TIME_2, FIRST_HALF, SECOND_HALF, SUDDEN_DEATH
from rugby_sim.engine.spatial.pitch import own_metres, x_at
from rugby_sim.engine.spatial.result_adapter import spatial_result_to_match_result
from rugby_sim.models.position import Position
from tests.spatial_moments import carries_it, kicked_off, play_until, told


def _just_before_the_end_of(sim, period, score: tuple) -> None:
    sim.periods._now = period
    sim.state.period_ends_at = period.ends_at * 60.0
    sim.state.clock_seconds = period.ends_at * 60.0 - 1
    sim.state.score.update(home=score[0], away=score[1])


def _whistle(sim) -> None:
    """The time is up and the ball is dead."""
    sim.state.clock_seconds = sim.state.period_ends_at + 1
    sim.next.scrum("home", (60.0, 35.0))


def test_the_other_side_kicks_off_after_half_time():
    sim = kicked_off()
    first = sim.periods._kicks_off
    _just_before_the_end_of(sim, FIRST_HALF, (7, 3))
    _whistle(sim)
    assert sim.phase.clock_stands and sim.phase.then.by != first
    assert sim.state.clock_seconds == 40 * 60 and not sim.finished
    clock = sim.state.clock_seconds
    sim.step()
    assert sim.state.clock_seconds == clock, "nothing counts during the break"
    play_until(sim, lambda: sim.state.clock_seconds > clock, 20)


def test_the_teams_change_ends_only_for_those_who_watch():
    """For the engine the home side attacks the same way all match long, so half-time
    can't move the ball to the other end."""
    sim = kicked_off()
    carrier = carries_it(sim, "home", Position.NUMBER_8, 70, y=20.0)
    assert sim.periods.shown_at(carrier.point) == (round(carrier.x, 2), round(carrier.y, 2))
    sim.periods.turned = True
    assert sim.periods.shown_at(carrier.point) == (round(FIELD_X_MAX - carrier.x, 2), round(FIELD_Y_MAX - carrier.y, 2))
    assert own_metres("home", carrier.x) == pytest.approx(70, abs=0.5)


def test_a_half_ends_only_when_the_ball_is_dead():
    sim = kicked_off()
    _just_before_the_end_of(sim, SECOND_HALF, (20, 10))
    sim.state.clock_seconds += 30
    carries_it(sim, "away", Position.LOCK_1, 50)
    assert not sim.finished
    sim.next.lineout("away", (60.0, 0.0), after_a_penalty=True)
    assert not sim.finished, "a penalty is still played"
    sim.next.lineout("away", (60.0, 0.0))
    assert sim.finished


def test_a_try_after_the_time_is_up_is_still_converted():
    sim = kicked_off()
    _just_before_the_end_of(sim, SECOND_HALF, (20, 16))
    sim.state.clock_seconds += 30
    carries_it(sim, "away", Position.LEFT_WING, 99.5)
    play_until(sim, lambda: sim.finished, 100)
    assert sim.state.score["away"] in (21, 23)
    assert told(sim)[-1] in ("conversion", "conversion_missed")


def test_a_draw_stays_a_draw_unless_somebody_has_to_win():
    sim = kicked_off()
    _just_before_the_end_of(sim, SECOND_HALF, (13, 13))
    _whistle(sim)
    assert sim.finished and spatial_result_to_match_result(sim).shootout_winner is None


def test_a_knockout_match_goes_to_extra_time_and_on_until_somebody_scores():
    sim = kicked_off(decide_winner=True)
    _just_before_the_end_of(sim, SECOND_HALF, (13, 13))
    _whistle(sim)
    assert not sim.finished and sim.periods._now is EXTRA_TIME and sim.state.period_ends_at == 90 * 60
    _whistle(sim)
    assert sim.periods._now is EXTRA_TIME_2 and sim.state.period_ends_at == 100 * 60
    _whistle(sim)
    assert sim.periods._now is SUDDEN_DEATH
    assert [k for k in told(sim) if k in ("extra_time", "sudden_death")] == ["extra_time", "sudden_death"]
    sim.state.score["away"] += 3
    sim.next.kick_off("home")
    assert sim.finished and sim.state.score == {"home": 13, "away": 16}


def test_extra_time_with_a_winner_is_played_to_its_end():
    sim = kicked_off(decide_winner=True)
    _just_before_the_end_of(sim, EXTRA_TIME, (16, 13))
    _whistle(sim)
    assert not sim.finished and sim.periods._now is EXTRA_TIME_2
    _whistle(sim)
    assert sim.finished


def test_in_the_end_kicks_from_the_tee_decide_and_the_result_stays_level():
    sim = kicked_off(decide_winner=True)
    _just_before_the_end_of(sim, SUDDEN_DEATH, (13, 13))
    _whistle(sim)
    result = spatial_result_to_match_result(sim)
    assert sim.finished and (result.score_home, result.score_away) == (13, 13)
    winner = {"Home": "home", "Away": "away"}[result.shootout_winner]
    loser = "away" if winner == "home" else "home"
    assert result.shootout_detail[winner]["made"] > result.shootout_detail[loser]["made"]
    assert told(sim)[-1] == "kicking_competition" and result.shootout_winner in sim.story.events[-1].text


def test_a_side_in_front_kicks_the_ball_out_when_the_time_is_up():
    sim = kicked_off()
    _just_before_the_end_of(sim, SECOND_HALF, (20, 17))
    sim.state.clock_seconds += 5
    ball = (x_at("home", 40), 35.0)
    assert kicking.at_a_ruck(sim, "home", ball) == "touch"
    assert kicking.at_a_ruck(sim, "away", ball) is None, "the other one keeps it"


def test_the_minutes_stop_at_the_end_of_the_half():
    sim = kicked_off()
    assert sim.state.minute == 0
    sim.state.clock_seconds = 40 * 60 + 90
    assert (sim.state.minute, sim.state.minutes) == (40, 40)


def test_the_kicker_is_the_same_for_the_whole_match_as_long_as_he_is_on():
    sim = kicked_off()
    kicker = sim.personnel.kicker("home")
    assert all(sim.personnel.kicker("home") is kicker for _ in range(20))
    kicker.on_field = False
    assert sim.personnel.kicker("home") is not kicker


def test_a_break_brings_everybody_to_his_place():
    sim = kicked_off()
    _just_before_the_end_of(sim, FIRST_HALF, (0, 0))
    _whistle(sim)
    places = sim.phase.then.places(sim)
    assert all(a.point == pytest.approx(places[a]) for a in sim.state.agents if a.on_field)
