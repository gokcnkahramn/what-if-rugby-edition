"""The laws of the game in the Spatial Engine: who gets the ball next, and where."""

import pytest

from rugby_sim.engine.spatial import mistakes, penalties, scoring
from rugby_sim.engine.spatial.kicks import RestartKick
from rugby_sim.engine.spatial.lineout import Lineout
from rugby_sim.engine.spatial.penalties import Advantage, Decision
from rugby_sim.engine.spatial.pitch import OTHER, distance, own_metres, x_at
from rugby_sim.engine.spatial.scrum import Scrum
from rugby_sim.models.position import Position
from tests.spatial_moments import agent, carries_it, comes_next, kicked_off, play_until, told

SIDES = ("home", "away")
MIDDLE = (60.0, 35.0)


@pytest.fixture
def sim():
    return kicked_off()


def _penalty(sim, side: str, metres: float, y: float = 20.0, committed_in: str = "scrum") -> None:
    """`side` gets one, so far from its own line."""
    culprit = agent(sim, OTHER[side], Position.OPENSIDE_FLANKER)
    penalties.award(sim, culprit, committed_in, (x_at(side, metres), y))


def _always(monkeypatch, name: str, value: float) -> None:
    monkeypatch.setattr(scoring, name, lambda *args: value)


# -- after points ---------------------------------------------------------------------

@pytest.mark.parametrize("side", SIDES)
def test_after_a_try_comes_the_conversion_in_line_with_it_and_then_the_other_side_kicks_off(sim, side):
    wing = carries_it(sim, side, Position.LEFT_WING, 99.5, y=6.0)
    play_until(sim, lambda: sim.state.score[side] == 5, 5)
    conversion = comes_next(sim)
    assert (conversion.by, conversion.kind, conversion.mark[1]) == (side, "conversion", wing.y)
    play_until(sim, lambda: sim.phase is conversion, 100)
    kick_off = comes_next(sim)
    assert isinstance(kick_off, RestartKick) and kick_off.by == OTHER[side]
    assert own_metres(kick_off.by, kick_off.start[0]) == 50


@pytest.mark.parametrize("side", SIDES)
def test_team_mates_run_to_the_one_who_scored_and_are_back_for_the_conversion(sim, side):
    scorer = carries_it(sim, side, Position.LEFT_WING, 99.5, y=6.0)
    for number, mate in enumerate(a for a in sim.state.playing(side) if a is not scorer):
        mate.stands_at((x_at(side, 80.0), 4.0 + 2 * number))
    play_until(sim, lambda: sim.state.score[side] == 5, 5)
    conversion = comes_next(sim)
    play_until(sim, lambda: sum(a.celebrating for a in sim.state.agents) >= 4, 15)
    happy = [a for a in sim.state.agents if a.celebrating]
    assert scorer in happy and {a.team_side for a in happy} == {side}
    assert all(distance(a.point, scorer.point) < 6 for a in happy)
    play_until(sim, lambda: sim.phase is conversion, 100)
    assert not any(a.celebrating for a in sim.state.agents)
    assert all(distance(a.point, point) < 3 for a, point in conversion.places(sim).items())


def test_after_a_penalty_goal_the_other_side_kicks_off_from_halfway(sim, monkeypatch):
    _always(monkeypatch, "chance_of_a_goal", 1.0)
    sim.next.shot_at_goal("home", (x_at("home", 80), 35.0))
    play_until(sim, lambda: sim.state.score["home"] == 3, 100)
    kick_off = comes_next(sim)
    assert (kick_off.by, own_metres("away", kick_off.start[0])) == ("away", 50)


def test_after_a_missed_penalty_the_other_side_drops_out_from_its_22(sim, monkeypatch):
    _always(monkeypatch, "chance_of_a_goal", 0.0)
    sim.next.shot_at_goal("home", (x_at("home", 80), 35.0))
    play_until(sim, lambda: "penalty_missed" in told(sim), 100)
    drop_out = comes_next(sim)
    assert (drop_out.by, own_metres("away", drop_out.start[0])) == ("away", 22)


@pytest.mark.parametrize("over, points", [(1.0, 3), (0.0, 0)])
def test_a_drop_goal_comes_out_of_play(sim, monkeypatch, over, points):
    _always(monkeypatch, "drops_it_over", over)
    kicker = carries_it(sim, "home", Position.FLY_HALF, 75)
    sim.next.drop_goal(kicker)
    restart = comes_next(sim)
    assert sim.state.score == {"home": points, "away": 0}
    assert sim.box.of("home", kicker.player).drop_goals == points // 3
    assert (restart.by, own_metres("away", restart.start[0])) == ("away", 50 if points else 22)


# -- into touch and over the line --------------------------------------------------------

@pytest.mark.parametrize("side", SIDES)
def test_somebody_who_runs_into_touch_loses_the_throw(sim, side):
    carrier = carries_it(sim, side, Position.RIGHT_WING, 50, y=0.5)
    carrier.vy = -6.0
    lineout = comes_next(sim, 1)
    assert isinstance(lineout, Lineout) and lineout.side == OTHER[side]
    assert lineout.mark == (pytest.approx(carrier.x, abs=1), 0.0)


@pytest.mark.parametrize("kicked_from, throw_at", [(15, 60), (40, 40)])
def test_a_kick_straight_out_only_gains_ground_from_the_own_22(sim, monkeypatch, kicked_from, throw_at):
    kicker = carries_it(sim, "home", Position.FLY_HALF, kicked_from)
    monkeypatch.setattr(sim.rng, "random", lambda: 0.0)  # it doesn't bounce first
    sim.next.kick(kicker, "touch", kicker.point, (x_at("home", 60), 0.0), 2.0, goes_out=True)
    lineout = comes_next(sim)
    assert lineout.side == "away" and own_metres("home", lineout.mark[0]) == pytest.approx(throw_at)


@pytest.mark.parametrize("kind, metres, gets_there, by_them_from", [
    ("long", 112, None, 22),  # over the dead-ball line
    ("long", 104, "away", 0),  # they have to make it dead
])
def test_a_kick_behind_the_line_that_brings_no_try_means_a_drop_out(sim, kind, metres, gets_there, by_them_from):
    kicker = carries_it(sim, "home", Position.FULLBACK, 70)
    landing = (x_at("home", metres), 35.0)
    if gets_there:
        agent(sim, gets_there, Position.FULLBACK).stands_at(landing)
    sim.next.kick(kicker, kind, kicker.point, landing, 1.0)
    drop_out = comes_next(sim)
    assert (drop_out.by, own_metres("away", drop_out.start[0])) == ("away", by_them_from)
    assert sim.state.score == {"home": 0, "away": 0}


def test_whoever_is_first_at_a_kick_behind_the_line_has_scored(sim):
    kicker = carries_it(sim, "home", Position.FLY_HALF, 90)
    landing = (x_at("home", 103), 30.0)
    wing = agent(sim, "home", Position.RIGHT_WING)
    wing.stands_at(landing)
    sim.next.kick(kicker, "grubber", kicker.point, landing, 1.0)
    comes_next(sim)
    assert sim.state.score["home"] == 5 and sim.box.of("home", wing.player).tries == 1
    assert "try_grubber" in told(sim)


def test_after_a_knock_on_the_other_side_has_the_scrum(sim):
    carrier = carries_it(sim, "home", Position.HOOKER, 50)
    mistakes.knock_on(sim, carrier, carrier.point)  # nobody is close enough to play on
    scrum = comes_next(sim)
    assert isinstance(scrum, Scrum) and scrum.side == "away"
    assert sim.box.teams["home"].turnovers_conceded == sim.box.teams["away"].turnovers_won == 1


# -- penalties ------------------------------------------------------------------------------

@pytest.mark.parametrize("side", SIDES)
def test_a_penalty_kicked_to_touch_gains_ground_and_keeps_the_throw(sim, side):
    sim.manual_penalty_sides = {side}
    _penalty(sim, side, 30)
    sim.resolve_pending_decision("touch")
    lineout = comes_next(sim)
    assert isinstance(lineout, Lineout) and lineout.side == side
    assert own_metres(side, lineout.mark[0]) >= 40
    assert lineout.mark[1] == 0.0, "on the nearer side of the pitch"


def test_a_penalty_close_to_the_line_is_never_taken_closer_than_five_metres(sim):
    sim.manual_penalty_sides = {"home"}
    _penalty(sim, "home", 99, y=1.0)
    sim.resolve_pending_decision("scrum")
    assert own_metres("home", comes_next(sim).mark[0]) == 95


@pytest.mark.parametrize("choice, comes", [("posts", scoring.GoalKick), ("scrum", Scrum), ("quick_tap", penalties.QuickTap)])
def test_the_manager_decides_what_becomes_of_a_penalty(sim, choice, comes):
    sim.manual_penalty_sides = {"home"}
    _penalty(sim, "home", 80, y=35.0)
    assert sim.paused and sim.pending_penalty["can_go_for_posts"]
    clock = sim.state.clock_seconds
    sim.step()
    assert sim.state.clock_seconds == clock, "the match waits"
    sim.resolve_pending_decision(choice)
    assert not sim.paused and sim.pending_penalty is None
    assert isinstance(comes_next(sim), comes)


def test_a_kick_at_goal_from_the_own_half_is_no_choice(sim):
    sim.manual_penalty_sides = {"home"}
    _penalty(sim, "home", 30)
    assert not sim.pending_penalty["can_go_for_posts"]
    sim.resolve_pending_decision("posts")
    assert isinstance(comes_next(sim), Lineout)


# -- advantage --------------------------------------------------------------------------------

def _advantage_for(sim, side: str, metres: float) -> None:
    sim.advantage = Advantage(side, (x_at(side, metres), 35.0), sim.state.time + 10)


@pytest.mark.parametrize("managed", [set(), {"home"}])
def test_the_side_that_loses_the_ball_under_advantage_gets_its_penalty(sim, managed):
    sim.manual_penalty_sides = managed
    carries_it(sim, "home", Position.NUMBER_8, 50)
    _advantage_for(sim, "home", 48)
    sim.next.picks_up(agent(sim, "away", Position.OPENSIDE_FLANKER))
    assert sim.advantage is None
    if managed:
        assert sim.pending_penalty["team"] == "home"
        assert own_metres("home", sim.pending_penalty["point"][0]) == 48
    else:
        assert comes_next(sim).side in ("home", None)  # None: a kick at goal


def test_an_advantage_is_realised_once_ground_has_been_made(sim):
    carries_it(sim, "home", Position.LEFT_WING, 60)
    _advantage_for(sim, "home", 40)
    sim.step()
    assert sim.advantage is None and told(sim)[-1] == "advantage"
    sim.next.picks_up(agent(sim, "away", Position.OPENSIDE_FLANKER))
    assert not isinstance(sim.phase, Decision) and sim.pending_penalty is None


def test_an_advantage_is_realised_by_keeping_the_ball_for_long_enough(sim):
    carries_it(sim, "home", Position.LEFT_WING, 50)
    _advantage_for(sim, "home", 49)
    sim.state.time += 11
    sim.step()
    assert sim.advantage is None and told(sim)[-1] == "advantage"


def test_there_is_no_penalty_on_top_of_a_try_under_advantage(sim):
    sim.manual_penalty_sides = {"home"}
    scorer = carries_it(sim, "home", Position.LEFT_WING, 99.5)
    _advantage_for(sim, "home", 95)
    conversion = comes_next(sim)
    assert sim.state.score["home"] == 5 and conversion.kind == "conversion"
    assert sim.pending_penalty is None and sim.advantage is None
    assert sim.story.events[-1].kind == "try_advantage" and sim.story.events[-1].player == scorer.player.name


def test_play_only_goes_on_for_a_side_that_has_the_ball(sim, monkeypatch):
    monkeypatch.setattr(penalties, "PLAYS_ON", 1.0)
    monkeypatch.setattr(penalties.cards, "maybe_shown", lambda *args: False)
    carries_it(sim, "home", Position.HOOKER, 50)
    _penalty(sim, "home", 50, committed_in="defence")
    assert sim.advantage.side == "home" and not isinstance(sim.phase, Decision)
    sim.advantage = None
    _penalty(sim, "away", 50, committed_in="attack")
    assert sim.advantage is None and comes_next(sim).side in ("away", None)
