"""Which plan suits a side and which one pays (`engine/rules/matchups.py`)."""

from dataclasses import replace

import pytest

from rugby_sim.engine.rules.matchups import (
    MOST, favourite_pays, natural_plan, outlook, plan_pays, plays_by_itself, strengths,
)
from rugby_sim.engine.rules.tactics import TACTIC_CHOICES
from rugby_sim.models.position import BACKS, FORWARDS

from squads import make_squad

AXES = ("attack_shape", "defensive_style", "kick_tendency")


def side(who=(), seed=1, **more):
    """A squad whose players in `who` have that much more of some abilities."""
    team = make_squad("Side", seed)
    for position, slot in list(team.lineup.starters.items()):
        if position in who:
            attributes = slot.player.attributes
            changed = {name: max(1, min(100, getattr(attributes, name) + by)) for name, by in more.items()}
            team.lineup.set_starter(position, replace(slot.player, attributes=replace(attributes, **changed)))
    return team.lineup


def known(lineup):
    return strengths(lineup.starters.values())


EVERYBODY = FORWARDS | BACKS
# What a side is better at, and which end of the axis that speaks for.
SPEAKS_FOR = [
    ("attack_shape", 1, FORWARDS, {"strength": 30}),
    ("attack_shape", 1, FORWARDS, {"tackling": 30}),
    ("attack_shape", -1, BACKS, {"pace": 25, "footwork": 25, "offload": 25}),
    ("attack_shape", -1, BACKS, {"tackling": 30, "positioning": 30}),
    ("defensive_style", 1, EVERYBODY, {"tackle_technique": 25}),
    ("defensive_style", -1, EVERYBODY, {"positioning": 25}),
    ("defensive_style", -1, BACKS, {"pace": 25, "footwork": 25, "offload": 25}),
    ("kick_tendency", 1, EVERYBODY, {"kicking_game": 25, "aerial": 25}),
    ("kick_tendency", -1, EVERYBODY, {"handling": 25}),
]


@pytest.mark.parametrize("axis, end, who, more", SPEAKS_FOR)
def test_a_side_plays_to_what_it_is_good_at_and_it_pays(axis, end, who, more):
    ordinary, better = known(side()), known(side(who, **more))
    assert end * natural_plan(axis, better) > end * natural_plan(axis, ordinary)
    assert plan_pays(axis, end * 0.8, better, ordinary) > 0
    # Seen from the other side: what is worth it there is the opposite.
    assert plan_pays(axis, end * 0.8, ordinary, better) < 0


@pytest.mark.parametrize("axis", AXES)
def test_a_plan_that_is_wrong_costs_as_much_as_the_right_one_wins(axis):
    own, theirs = known(side(seed=3)), known(side(seed=8))
    right = plan_pays(axis, 0.8, own, theirs)
    assert right != 0
    assert plan_pays(axis, -0.8, own, theirs) == pytest.approx(-right)
    assert plan_pays(axis, 0.0, own, theirs) == 0
    assert plan_pays(axis, 0.8, theirs, own) == pytest.approx(-right)


@pytest.mark.parametrize("axis", AXES)
def test_no_plan_is_right_against_everybody(axis):
    sides = [known(side(seed=seed)) for seed in range(12)]
    worth = [[plan_pays(axis, 0.8, own, theirs) for theirs in sides if theirs is not own] for own in sides]
    assert sum(min(row) < 0 < max(row) for row in worth) >= 10  # of 12: all but the most extreme
    assert max(abs(points) for row in worth for points in row) <= 0.8 * MOST


def test_being_better_at_everything_speaks_for_no_plan():
    everything = {name: 10 for name in (
        "strength", "tackling", "pace", "footwork", "offload", "positioning", "tackle_technique", "handling",
        "kicking_game", "aerial")}
    own, theirs = known(side(EVERYBODY, **everything)), known(side())
    assert all(abs(plan_pays(axis, 0.8, own, theirs)) < 2.5 for axis in AXES)


def test_looking_for_one_player_pays_only_if_he_is_much_better_with_the_ball():
    slots = sorted(side().starters.values(), key=lambda slot: slot.sub_ratings["attack"])
    weakest, best = slots[0].player.name, slots[-1].player.name
    assert favourite_pays(slots, weakest) < 0 < favourite_pays(slots, best)
    assert favourite_pays(slots, None) == favourite_pays(slots, "Somebody else") == 0


@pytest.mark.parametrize("axis, plays, more", [
    ("kick_tendency", "kick_heavy", {"kicking_game": 30, "aerial": 30}),
    ("kick_tendency", "ball_in_hand", {"handling": 40}),
    ("defensive_style", "blitz", {"tackle_technique": 40}),
    ("defensive_style", "drift", {"positioning": 40}),
])
def test_what_a_side_does_if_nobody_chooses(axis, plays, more):
    assert plays_by_itself(side(EVERYBODY, **more).starters.values())[axis] == plays


@pytest.mark.parametrize("axis", AXES)
def test_a_manager_hears_what_every_choice_pays_and_why(axis):
    own, theirs = known(side(seed=3)), known(side(seed=8))
    pays, ahead = outlook(axis, own, theirs)
    assert pays.pop("") == plan_pays(axis, natural_plan(axis, own), own, theirs)
    assert pays == {choice: plan_pays(axis, plan, own, theirs) for choice, plan in TACTIC_CHOICES[axis].items()}
    # What speaks for the first end comes first, and the end where the side is further ahead pays.
    ahead_by = list(ahead.values())
    assert max(pays, key=pays.get) == max(pays, key=lambda choice: TACTIC_CHOICES[axis][choice] * (sum(ahead_by[:2]) - sum(ahead_by[2:])))
