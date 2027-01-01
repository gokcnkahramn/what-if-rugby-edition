"""Only those who are there for a part of the game count for what a side is worth in it."""

from rugby_sim.engine import MatchEngine
from rugby_sim.models.position import Position
from tests.squads import make_squad


def _side_in_the_air(who_catches_everything: Position = None) -> float:
    home = make_squad("Home", 1)
    if who_catches_everything is not None:
        home.lineup.starters[who_catches_everything].player.attributes.aerial = 100
    engine = MatchEngine(home, make_squad("Away", 2), seed=1)
    engine.start()
    return engine._team_sub_rating(home, "aerial")


def test_a_prop_who_catches_well_changes_nothing_but_a_full_back_does():
    assert _side_in_the_air(Position.TIGHTHEAD_PROP) == _side_in_the_air() < _side_in_the_air(Position.FULLBACK)
