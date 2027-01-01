"""How a side lines up on the Spatial Engine depends on what its manager wants."""

import statistics

import pytest

from rugby_sim.engine.rules.tactics import TACTIC_CHOICES
from rugby_sim.engine.spatial import shapes
from rugby_sim.engine.spatial.formations import AT_A_LINEOUT, AT_A_RUCK, AT_A_SCRUM, drawn
from rugby_sim.engine.spatial.pitch import own_metres
from rugby_sim.models.position import FORWARDS, Position
from tests.spatial_moments import agent, kicked_off, play_until

BALANCED = {axis: "balanced" for axis in TACTIC_CHOICES}
# The middle of the field, close to one touchline: there is room to one side.
BALL, TO_THE_OPEN_SIDE = (60.0, 12.0), 1


def match_with(side: str, **choices):
    return kicked_off(**{f"{one}_tactics": {**BALANCED, **(choices if one == side else {})} for one in ("home", "away")})


def attack(**choices) -> dict:
    """Position -> (across, back), of the home side with the ball."""
    sim = match_with("home", **choices)
    places = shapes.attack_at_a_ruck("home", BALL, TO_THE_OPEN_SIDE, sim.state.playing("home"), sim.plans["home"])
    return {a.position: (y - BALL[1], BALL[0] - x) for a, (x, y) in places.items()}


def defence(ball=BALL, **choices):
    """(position -> (across, metres behind the ball), who waits deep), of the away side."""
    sim = match_with("away", **choices)
    found = shapes.defence_line("away", ball, TO_THE_OPEN_SIDE, sim.state.playing("away"), sim.plans["away"])
    return {a.position: (y - ball[1], x - ball[0]) for a, (x, y) in found.places.items()}, {a.position for a in found.deep}


def furthest_out(places: dict, among=None) -> float:
    return max(across for position, (across, _) in places.items() if among is None or position in among)


# -- with the ball ------------------------------------------------------------------------------

def test_through_the_forwards_everybody_is_close_to_the_ruck():
    tight, usual, wide = (attack(attack_shape=shape) for shape in ("forward_heavy", "balanced", "backs_heavy"))
    assert furthest_out(tight) < furthest_out(usual) - 4 and furthest_out(usual) < furthest_out(wide)
    assert furthest_out(tight, FORWARDS) < 20 < furthest_out(usual, FORWARDS)


def test_out_to_the_backs_the_full_back_is_one_of_the_line():
    tight, usual, wide = (attack(attack_shape=shape) for shape in ("forward_heavy", "balanced", "backs_heavy"))
    centre, full_back = wide[Position.OUTSIDE_CENTRE], wide[Position.FULLBACK]
    assert full_back[0] > centre[0] and abs(full_back[1] - centre[1]) < 3
    assert usual[Position.FULLBACK][1] > usual[Position.OUTSIDE_CENTRE][1] + 5
    assert tight[Position.FULLBACK][1] > usual[Position.FULLBACK][1]  # he stays at home


def test_who_wants_to_kick_has_his_backs_deeper():
    kicks, runs = attack(kick_tendency="kick_heavy"), attack(kick_tendency="ball_in_hand")
    for position in (Position.FLY_HALF, Position.INSIDE_CENTRE, Position.FULLBACK):
        assert kicks[position][1] > runs[position][1] * 1.2
    assert kicks[Position.SCRUM_HALF] == pytest.approx(runs[Position.SCRUM_HALF])


@pytest.mark.parametrize("drawings", [AT_A_RUCK, AT_A_SCRUM, AT_A_LINEOUT])
@pytest.mark.parametrize("plan", [-1.0, -0.4, 0.0, 0.7, 1.0])
def test_every_drawing_can_be_played(drawings, plan):
    formation = drawn(drawings, plan)
    assert set(formation.backs) == set(drawings[0].backs) and len(formation.forwards) == len(drawings[0].forwards)
    places = [*formation.backs.values(), *formation.wings, *formation.forwards]
    assert all(back > 0 for _, back in places)  # nobody is offside
    assert all(max(abs(a - c), abs(b - d)) > 1 for i, (a, b) in enumerate(places) for c, d in places[:i])  # or stands on somebody's feet
    assert formation.width > max(across for across, _ in places)
    if drawings is not AT_A_LINEOUT:  # there the scrum-half stands in between
        fly_half, half = formation.backs[Position.FLY_HALF], formation.backs[Position.SCRUM_HALF]
        assert ((fly_half[0] - half[0]) ** 2 + (fly_half[1] - half[1]) ** 2) ** 0.5 < 16  # as far as he passes


# -- without the ball ------------------------------------------------------------------------------

def test_a_blitz_stands_close_and_narrow_and_a_drift_gives_ground():
    (blitz, _), (usual, _), (drift, _) = (defence(defensive_style=style) for style in ("blitz", "balanced", "drift"))
    front = {Position.TIGHTHEAD_PROP, Position.LOCK_1, Position.INSIDE_CENTRE, Position.OUTSIDE_CENTRE}
    how_far = [statistics.mean(places[position][1] for position in front) for places in (blitz, usual, drift)]
    assert 1.2 < how_far[0] < how_far[1] - 0.5 and how_far[1] < how_far[2] - 0.5
    assert furthest_out(blitz, front | {Position.LEFT_WING}) < furthest_out(usual, front | {Position.LEFT_WING}) < furthest_out(drift, front | {Position.LEFT_WING})


def test_in_a_drift_the_ones_further_out_hang_back():
    places, _ = defence(defensive_style="drift")
    assert places[Position.OUTSIDE_CENTRE][1] > places[Position.TIGHTHEAD_PROP][1] + 0.8
    places, _ = defence(defensive_style="blitz")
    assert places[Position.OUTSIDE_CENTRE][1] == pytest.approx(places[Position.TIGHTHEAD_PROP][1])


def test_who_likes_to_kick_expects_one_back():
    ball = (110.0 - 60.0, 12.0)  # 60 m from the line of the away side
    assert own_metres("away", ball[0]) == 60
    kickers, runners = defence(ball, kick_tendency="kick_heavy"), defence(ball, kick_tendency="ball_in_hand")
    wings = {Position.LEFT_WING, Position.RIGHT_WING}
    assert len(kickers[1] & wings) == 2 and len(runners[1] & wings) == 1
    assert kickers[0][Position.FULLBACK][1] > runners[0][Position.FULLBACK][1] + 5


# -- in a match ----------------------------------------------------------------------------------------

def test_a_change_of_plan_shows_at_the_next_ruck():
    sim = match_with("home")
    waits_deep = []
    for shape in ("backs_heavy", "forward_heavy"):
        sim.update_tactics("home", {**BALANCED, "attack_shape": shape})
        now = sim.phase
        play_until(sim, lambda: sim.phase is not now and type(sim.phase).__name__ == "Ruck" and sim.phase.side == "home")
        full_back = agent(sim, "home", Position.FULLBACK)
        waits_deep.append(sim.phase.point[0] - sim.phase.lines_up.get(full_back, (0, 0))[0])
    assert waits_deep[0] < waits_deep[1] - 3
