import random

import pytest

from rugby_sim.data import POOLS
from rugby_sim.data.sources.auto_draft import auto_draft_lineup, auto_draft_team, random_draft_lineup
from rugby_sim.models import Position
from tests.squads import make_player

FRONT_ROW = {Position.LOOSEHEAD_PROP, Position.HOOKER, Position.TIGHTHEAD_PROP}


def _pool(per_position: int = 2, seasons: int = 1) -> list:
    """`seasons` > 1: everybody is in it once per season, as in the catalog."""
    rng = random.Random(4)
    return [make_player(f"{position.value} {n}", position, rng)
            for position in Position for n in range(per_position) for _season in range(seasons)]


@pytest.mark.parametrize("draft", [auto_draft_lineup, random_draft_lineup])
def test_nobody_is_named_twice_not_even_on_the_bench(draft):
    lineup = draft(_pool(seasons=3))
    names = [p.name for p in lineup.matchday_squad()]
    assert len(names) == 23 and len(set(names)) == 23


@pytest.mark.parametrize("draft", [auto_draft_lineup, random_draft_lineup])
def test_everybody_plays_where_he_is_at_home_and_the_bench_has_a_front_row(draft):
    lineup = draft(_pool())
    # Left and right wing, or both locks, are nearly the same job: swapping them is fine.
    assert all(slot.player.familiarity(position) > 0.9 for position, slot in lineup.starters.items())
    assert FRONT_ROW <= {p.natural_position for p in lineup.bench}


def test_who_chooses_out_of_more_players_gets_a_better_team():
    pool = _pool(per_position=12)
    worth = [sum(slot.fit_rating for seed in range(12) for slot in random_draft_lineup(pool, rng=random.Random(seed), choices=choices).starters.values())
             for choices in (1, 2, 4)]
    assert worth == sorted(worth) and worth[0] < worth[2]


def test_the_whole_team_counts_not_each_shirt_by_itself():
    """The best player of two positions goes where nobody else can play."""
    rng = random.Random(7)
    pool = [p for p in _pool(per_position=1) if p.natural_position not in (Position.FLY_HALF, Position.FULLBACK)]
    star = make_player("Star", Position.FLY_HALF, rng, level=90)
    star.also_plays = (Position.FULLBACK,)
    good_fly_half = make_player("Good fly-half", Position.FLY_HALF, rng, level=80)
    lineup = auto_draft_lineup(pool + [star, good_fly_half])
    assert lineup.starters[Position.FULLBACK].player is star
    assert lineup.starters[Position.FLY_HALF].player is good_fly_half


def test_a_pool_that_is_too_small_leaves_shirts_empty():
    lineup = auto_draft_lineup(_pool(per_position=1)[:10])
    assert len(lineup.starters) == 10 and lineup.bench == []
    assert auto_draft_lineup([]).starters == {}


def test_a_lineup_with_the_same_person_on_the_bench_is_refused():
    lineup = auto_draft_lineup(_pool())
    lineup.bench[0] = lineup.starters[Position.HOOKER].player
    assert any("multiple positions" in problem and "bench" in problem for problem in lineup.validate())


def test_auto_draft_lineup_fills_all_15_and_validates():
    pool = POOLS["ENG"]()
    lineup = auto_draft_lineup(pool)
    assert len(lineup.starters) == 15
    assert lineup.captain is not None
    assert lineup.validate() == []


def test_auto_draft_lineup_picks_strong_fits_not_just_first_available():
    pool = POOLS["ENG"]()
    lineup = auto_draft_lineup(pool)
    # every slot's occupant should be at least as good a fit at that slot
    # as every other player still left unassigned when it was filled -
    # approximate check: the chosen player's fit beats the pool's median.
    fits = sorted(p.rating_at(Position.FLY_HALF) for p in pool)
    median = fits[len(fits) // 2]
    assert lineup.starters[Position.FLY_HALF].player.rating_at(Position.FLY_HALF) >= median


def test_auto_draft_team_has_a_usable_bench():
    pool = POOLS["FRA"]()
    team = auto_draft_team("France (auto)", pool, short_code="FRA")
    assert team.name == "France (auto)"
    assert len(team.lineup.bench) <= 8
    assert team.lineup.validate() == []
