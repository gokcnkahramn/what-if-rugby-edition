"""Coaches use their bench as real ones do, and nobody else's."""

import re
import statistics as st

from rugby_sim.engine import MatchEngine
from rugby_sim.models import Position

from tests.spatial_moments import kicked_off
from tests.squads import make_squad

_CHANGE = re.compile(r"Substitution: (.+) replaces (.+) \((\w+), ([\w-]+)\)\.")


def _match(seed, **options):
    return MatchEngine(make_squad("Home", 1), make_squad("Away", 2), seed=seed, **options)


def _changes(result):
    """(minute, who comes on, team, position)"""
    found = [(e.minute, _CHANGE.search(e.text)) for e in result.events]
    return [(minute, m[1], m[3], Position(m[4])) for minute, m in found if m]


def test_a_side_brings_on_most_of_its_bench():
    results = [_match(seed).run() for seed in range(30)]
    used = [stats.substitutions for result in results for stats in result.stats.values()]
    assert 6 <= st.mean(used) <= 8


def test_the_front_row_goes_first_and_everybody_plays_where_he_can():
    squads = {name: make_squad(name, seed) for name, seed in (("Home", 1), ("Away", 2))}
    bench = {p.name: p for team in squads.values() for p in team.lineup.bench}
    minutes = {"front": [], "back": []}
    for seed in range(20):
        for minute, incoming, _team, position in _changes(MatchEngine(*squads.values(), seed=seed).run()):
            assert bench[incoming].familiarity(position) >= 0.9
            if "prop" in position.value or position is Position.HOOKER:
                minutes["front"].append(minute)
            elif position in (Position.FLY_HALF, Position.INSIDE_CENTRE, Position.OUTSIDE_CENTRE):
                minutes["back"].append(minute)
    assert st.mean(minutes["front"]) + 8 < st.mean(minutes["back"])


def test_a_managed_team_is_left_to_its_manager():
    engine = _match(4, decision_teams=["Home"])
    while not engine.is_finished():
        engine.finish()
        engine.resolve_pending_decision("auto")
    assert {team for _, _, team, _ in _changes(engine.result)} == {"Away"}


def test_the_assistant_takes_over_when_the_manager_skips_to_the_end():
    engine = _match(4, decision_teams=["Home"])
    engine.assistant_in_charge = True
    while not engine.is_finished():
        engine.finish()
        engine.resolve_pending_decision("auto")
    assert {team for _, _, team, _ in _changes(engine.result)} == {"Home", "Away"}


def test_the_spatial_engine_uses_the_same_plan():
    sim = kicked_off()
    sim.personnel.in_the_changing_room()
    assert sim.personnel.used == {"home": 0, "away": 0}
    sim.state.clock_seconds, sim.state.period_ends_at = 79 * 60, 80 * 60
    sim.personnel.in_the_changing_room()
    assert all(5 <= used <= 8 for used in sim.personnel.used.values())
    bench = {p.name: p for team in (sim.home, sim.away) for p in team.lineup.bench}
    for change in sim.state.substitutions:
        assert bench[change["in"]].familiarity(Position(change["position"])) >= 0.9
