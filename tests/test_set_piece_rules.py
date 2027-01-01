"""Scrum and lineout strength (`engine/rules/set_pieces.py`), used by both engines."""
import random
from collections import Counter

import pytest

from rugby_sim.data.sources.ability_scale import attributes_at
from rugby_sim.engine.rules import set_pieces
from rugby_sim.models import Player, Position
from rugby_sim.models.team import SquadSlot
from tests.squads import make_squad


def _today(_member, value):
    return value


def _pack(level=75, **instead):
    """The starting XV; `instead` puts somebody else in a shirt, or nobody."""
    team = make_squad("Pack", seed=3, level=level)
    slots = dict(team.lineup.starters)
    for name, player in instead.items():
        position = Position[name]
        if player is None:
            del slots[position]
        else:
            slots[position] = SquadSlot(position=position, player=player)
    return list(slots.values())


@pytest.fixture
def wing():
    """A good one, with what wings can and can't do."""
    return Player("Wing", "Home", Position.LEFT_WING, attributes_at(Position.LEFT_WING, 0.7, "Wing"))


def test_a_wing_in_the_front_row_ruins_the_scrum(wing):
    good = set_pieces.scrum_strength(_pack(), _today)
    bad = set_pieces.scrum_strength(_pack(TIGHTHEAD_PROP=wing), _today)
    assert bad < good - 8
    before, after = set_pieces.scrum_chances(good, good), set_pieces.scrum_chances(bad, good)
    assert after.lost > before.lost and after.penalty_conceded > before.penalty_conceded + 0.05
    assert after.penalty_won < before.penalty_won


def test_a_back_out_of_position_changes_nothing_in_the_scrum(wing):
    assert set_pieces.scrum_strength(_pack(FLY_HALF=wing), _today) == set_pieces.scrum_strength(_pack(), _today)


def test_a_pack_of_seven_is_weaker():
    assert set_pieces.scrum_strength(_pack(LOCK_1=None), _today) < set_pieces.scrum_strength(_pack(), _today) * 0.9


def test_the_throw_needs_a_hooker_and_the_jump_needs_locks(wing):
    own = set_pieces.own_throw_strength(_pack(), _today)
    assert set_pieces.own_throw_strength(_pack(HOOKER=wing), _today) < own - 10
    assert set_pieces.own_throw_strength(_pack(HOOKER=None), _today) < own / 1.5
    without_locks = _pack(LOCK_1=wing, LOCK_2=wing)
    assert set_pieces.jumping_strength(without_locks, _today) < set_pieces.jumping_strength(_pack(), _today)
    assert set_pieces.lineout_lost_chance(own, own) == pytest.approx(0.12)


def test_equal_packs_keep_their_own_ball_nine_times_in_ten():
    chances = set_pieces.scrum_chances(70, 70)
    rng = random.Random(1)
    drawn = Counter(chances.draw(rng) for _ in range(20000))
    assert (drawn["won"] + drawn["penalty_won"]) / 20000 == pytest.approx(0.87, abs=0.02)
    assert (drawn["penalty_won"] + drawn["penalty_conceded"]) / 20000 == pytest.approx(0.23, abs=0.02)
    assert drawn["lost"] / 20000 == pytest.approx(0.03, abs=0.01)
