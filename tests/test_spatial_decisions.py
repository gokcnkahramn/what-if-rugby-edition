"""What decides a contest in the Spatial Engine, and what the plan of a side does to its
game."""

from collections import Counter

import pytest

from rugby_sim.engine.rules.match_day import HOME_ADVANTAGE
from rugby_sim.engine.spatial import attack, contact, defence, kicking, ruck, scoring
from rugby_sim.engine.spatial.next_phase import NextPhase
from rugby_sim.engine.spatial.pitch import x_at
from rugby_sim.engine.spatial.ruck import Ruck
from rugby_sim.models.position import FORWARDS, Position
from tests.spatial_moments import agent, carries_it, kicked_off, make_match, play_until


@pytest.fixture
def sim():
    return kicked_off()


def _share(times: int, happens) -> float:
    return sum(bool(happens()) for _ in range(times)) / times


def _with(sim, side: str, **choices):
    sim.update_tactics(side, choices)
    return sim


# -- abilities ----------------------------------------------------------------------------

def test_the_better_player_wins_more_of_the_contact(sim):
    carrier, tackler = agent(sim, "home", Position.NUMBER_8), agent(sim, "away", Position.NUMBER_8)
    before = contact.edge(sim, carrier, tackler)
    tackler.stamina = 20
    assert contact.edge(sim, carrier, tackler) > before
    tackler.stamina, carrier.stamina = 100, 20
    assert contact.edge(sim, carrier, tackler) < before


def test_playing_at_home_helps_only_the_side_that_really_is_at_home():
    def ability(side: str, **options) -> float:
        sim = make_match(**options)
        return sim.day.ability(agent(sim, side, Position.HOOKER), 60)

    neutral = {side: ability(side) for side in ("home", "away")}
    assert ability("home", home_advantage_for="Home") == pytest.approx(neutral["home"] + HOME_ADVANTAGE)
    assert ability("away", home_advantage_for="Home") == neutral["away"]
    assert ability("away", home_advantage_for="Away") == pytest.approx(neutral["away"] + HOME_ADVANTAGE)


def test_a_kick_at_goal_is_harder_from_far_away_and_from_the_side(sim):
    kicker = sim.personnel.kicker("home")
    in_front, far, wide = ((x_at("home", metres), y) for metres, y in ((85, 35.0), (52, 35.0), (85, 3.0)))
    chance = {place: scoring.chance_of_a_goal(sim, kicker, place) for place in (in_front, far, wide)}
    assert chance[in_front] > 0.75 and chance[in_front] - chance[far] > 0.1 and chance[in_front] - chance[wide] > 0.1


def test_whoever_is_caught_alone_loses_more_balls(sim, monkeypatch):
    """With support right behind him, and with everybody far away."""
    monkeypatch.setattr(ruck, "CONTESTS", 1.0)

    def isolated(near: float) -> float:
        carrier = carries_it(sim, "home", Position.LEFT_WING, 50)
        for i, position in enumerate((Position.HOOKER, Position.NUMBER_8, Position.SCRUM_HALF)):
            agent(sim, "home", position).stands_at((carrier.x - near, 34.0 + i))
        jackal = agent(sim, "away", Position.OPENSIDE_FLANKER)
        jackal.stands_at((carrier.x + 1, 35.0))
        sim.next.ruck("home", carrier.point, 1, carrier, jackal)
        assert isinstance(sim.phase, Ruck)
        return sim.phase._isolated

    assert isolated(3.0) == 1.0 and isolated(20.0) > 2


def test_nobody_passes_to_himself_or_to_somebody_in_front_of_him(sim):
    """Also not for a kick, when the fly-half has the ball himself or is still on his way back."""
    fly_half, half = carries_it(sim, "home", Position.FLY_HALF, 50), agent(sim, "home", Position.SCRUM_HALF)
    assert kicking.as_a_play(sim, fly_half, "long") == ("kick", None, "box_kick")
    half.stands_at((fly_half.x - 2, 33.0))
    assert kicking.as_a_play(sim, half, "long") == ("kick", None, "box_kick")
    assert fly_half not in attack.can_pass_to(sim, half)
    half.stands_at((fly_half.x + 2, 33.0))
    assert kicking.as_a_play(sim, half, "long") == ("kick", fly_half, "long")


# -- plans ---------------------------------------------------------------------------------

def _first_receivers(sim) -> Counter:
    """Who gets the ball from the ruck, in the middle of the pitch."""
    half = carries_it(sim, "home", Position.SCRUM_HALF, 50)
    for i, a in enumerate(a for a in sim.state.playing("home") if a is not half):
        a.stands_at((half.x - 3.0, 36.0 + 0.8 * i))
    found = Counter()
    for _ in range(600):
        play = attack.choose_play(sim, half, 1, "ruck")
        found[play.name] += 1
        if play.first:
            found[play.first.player.name] += 1
    return found


def test_a_plan_through_the_forwards_gives_them_the_ball(sim):
    through_them = _first_receivers(_with(sim, "home", attack_shape="forward_heavy"))
    to_the_backs = _first_receivers(_with(sim, "home", attack_shape="backs_heavy"))
    assert through_them["forwards"] > 1.15 * to_the_backs["forwards"]
    assert to_the_backs["backs"] > 1.6 * through_them["backs"]


def test_the_favourite_sees_more_of_the_ball(sim):
    favourite = agent(sim, "home", Position.LOCK_2).player.name
    before = _first_receivers(sim)[favourite]
    assert _first_receivers(_with(sim, "home", favored_player=favourite))[favourite] > 1.3 * before


def test_a_blitz_comes_further_and_faster_than_a_drift(sim):
    ball = carries_it(sim, "home", Position.FLY_HALF, 50)
    start = sim.phase.start[0]
    sim.phase.is_loose = False
    ball.x -= 8  # the pass has gone back to him
    up = {style: defence._how_far_up(sim.phase, ball, _with(sim, "away", defensive_style=style).plans["away"].defensive_style)
          for style in ("blitz", "balanced", "drift")}
    assert up["blitz"] < up["balanced"] < up["drift"]
    assert abs(up["balanced"] - start) < 3


@pytest.mark.parametrize("metres", [15, 40])
def test_a_kicking_side_kicks_more(sim, metres):
    ball = (x_at("home", metres), 35.0)
    share = {plan: _share(800, lambda: kicking.at_a_ruck(_with(sim, "home", kick_tendency=plan), "home", ball))
             for plan in ("kick_heavy", "ball_in_hand")}
    assert share["kick_heavy"] > 1.5 * share["ball_in_hand"]


def test_the_kick_a_manager_likes_is_tried_more_often(sim):
    ball = (x_at("home", 75), 35.0)

    def kinds(**choices) -> Counter:
        _with(sim, "home", kick_tendency="kick_heavy", **choices)
        return Counter(kicking.at_a_ruck(sim, "home", ball) for _ in range(6000))

    assert kinds(kick_style="chip")["chip"] > 1.4 * kinds()["chip"]


def test_a_side_kicks_out_of_its_own_22_but_hardly_ever_in_front_of_the_other_line(sim):
    _with(sim, "home", kick_tendency="balanced")
    share = [_share(500, lambda: kicking.at_a_ruck(sim, "home", (x_at("home", metres), 35.0))) for metres in (5, 50, 85)]
    assert share[0] > 0.55 > 0.4 > share[1] > 0.1 > share[2]


# -- runs -------------------------------------------------------------------------------------

def test_with_nobody_in_front_of_him_a_wing_runs_all_the_way(sim):
    wing = carries_it(sim, "home", Position.LEFT_WING, 70, y=15.0)
    sim.phase._means_to = None  # he won't kick it back
    play_until(sim, lambda: sim.state.score["home"], 15)
    stats = sim.box.of("home", wing.player)
    assert stats.tries == 1 and stats.metres_gained == 30


def test_the_forwards_do_the_work_at_the_ruck(sim):
    carrier = carries_it(sim, "home", Position.INSIDE_CENTRE, 50)
    for i, a in enumerate(a for a in sim.state.playing("home") if a is not carrier):
        a.stands_at((carrier.x - 4.0, 28.0 + i))
    NextPhase(sim).ruck("home", carrier.point, 1, carrier, agent(sim, "away", Position.HOOKER))
    assert sim.phase.cleaners and all(a.position in FORWARDS for a in sim.phase.cleaners)
    assert sim.phase.half.position is Position.SCRUM_HALF
