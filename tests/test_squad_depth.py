import random
from collections import Counter

from rugby_sim.data.sources.squad_depth import lacks_depth, with_reserves
from rugby_sim.models import Position
from tests.squads import make_player

# Two of everybody are 30 players, enough for a match-day squad.
RNG = random.Random(11)
FULL_SQUAD = [make_player(f"{position.value} {n}", position, RNG) for position in Position for n in (1, 2)]


def test_a_squad_that_has_everybody_gets_nobody():
    assert not lacks_depth(FULL_SQUAD)
    assert with_reserves(FULL_SQUAD, [make_player("Reserve", Position.HOOKER, RNG)]) == FULL_SQUAD


def test_the_best_reserve_comes_in_for_the_kind_of_player_that_is_missing():
    one_hooker = [p for p in FULL_SQUAD if p.name != "Hooker 2"]
    reserves = [make_player("Weak hooker", Position.HOOKER, RNG, level=50),
                make_player("Good hooker", Position.HOOKER, RNG, level=80),
                make_player("Star wing", Position.LEFT_WING, RNG, level=95)]
    assert lacks_depth(one_hooker)
    assert [p.name for p in with_reserves(one_hooker, reserves)[len(one_hooker):]] == ["Good hooker"]


def test_nobody_is_called_up_twice_and_the_squad_reaches_23():
    first_fifteen = [p for p in FULL_SQUAD if p.name.endswith("1")]
    filled = with_reserves(first_fifteen, FULL_SQUAD)
    assert len(filled) == 23 and not lacks_depth(filled)
    assert max(Counter(p.key for p in filled).values()) == 1


def test_without_reserves_the_squad_stays_as_it_is():
    assert with_reserves(FULL_SQUAD[:10], []) == FULL_SQUAD[:10]
