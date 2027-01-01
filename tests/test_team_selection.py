"""What a manager does with his squad: who plays, who comes on and when. The same on both
engines."""

import random

import pytest

from rugby_sim.engine.rules.replacements import usual_changes
from rugby_sim.match_sessions import ENGINES, Refused, create_session
from rugby_sim.match_sessions.as_json import session_json
from rugby_sim.models.position import Position
from rugby_sim.tournament.availability import Absence
from rugby_sim.webapp_state import _register
from tests.app_client import play_to
from tests.squads import make_player, make_squad

HOME, AWAY = make_squad("Harbour", 1), make_squad("Valley", 2)
RESERVES = [make_player(f"Reserve {position.value}", position, random.Random(position.value), 60)
            for position in (Position.HOOKER, Position.FLY_HALF, Position.FULLBACK)]
HURT = make_player("Hurt", Position.LOCK_1, random.Random(4))
_register(HOME.lineup.matchday_squad() + AWAY.lineup.matchday_squad() + RESERVES + [HURT])


@pytest.fixture(params=ENGINES)
def engine(request):
    return request.param


def _match(engine="old", **more):
    return create_session(engine, HOME, AWAY, **{"seed": 3, "managed_sides": ("home",), "reserves": {"home": RESERVES}, **more})


def _starter(match, position):
    return match.sheet("home").at(position).player


def _players(listed):
    return [one.player for one in listed]


# -- before the match ------------------------------------------------------------------------

def test_everybody_of_the_squad_is_listed():
    state = session_json(_match(absent={"home": [Absence(HURT, 3, "injury")]}))["home"]
    assert [one["name"] for one in state["reserves"]] == [player.name for player in RESERVES]
    assert all(one["condition"] == 100 and one["form"] in range(-2, 3) and len(one["fits"]) == 15 for one in state["reserves"])
    [out] = state["absent"]
    assert (out["name"], out["matches"], out["reason"]) == ("Hurt", 3, "injury")


def test_reserves_change_nobody_elses_form():
    with_them, without = session_json(_match()), session_json(_match(reserves={}))
    for side in ("home", "away"):
        assert with_them[side]["lineup"] == without[side]["lineup"] and with_them[side]["bench"] == without[side]["bench"]


def test_a_reserve_can_start_or_sit_on_the_bench(engine):
    match, hooker, kicker = _match(engine), RESERVES[0], RESERVES[1]
    was_hooker, was_on_the_bench = _starter(match, Position.HOOKER), match.sheet("home").bench[6].player
    match.substitute("home", Position.HOOKER, hooker)
    match.call_up("home", was_on_the_bench, kicker)
    sheet = match.sheet("home")
    assert _starter(match, Position.HOOKER) is hooker and sheet.bench[6].player is kicker
    assert _players(sheet.reserves) == [was_hooker, was_on_the_bench, RESERVES[2]]
    match.kick_off()
    assert _starter(match, Position.HOOKER) is hooker and kicker in _players(match.sheet("home").bench)
    assert not match.sheet("home").reserves
    with pytest.raises(Refused):
        match.substitute("home", Position.HOOKER, was_hooker)
    with pytest.raises(Refused):
        match.call_up("home", kicker, was_on_the_bench)


def test_only_the_right_ones_can_be_called_up():
    match = _match()
    with pytest.raises(Refused, match="reserves"):
        match.call_up("home", match.sheet("home").bench[0].player, _starter(match, Position.HOOKER))
    with pytest.raises(Refused, match="bench"):
        match.call_up("home", _starter(match, Position.HOOKER), RESERVES[0])


def test_the_assistant_leaves_tired_players_out():
    tired = HOME.lineup.starters[Position.HOOKER].player
    match = _match(initial_condition={id(tired): 30.0})
    match.pick("home")
    sheet = match.sheet("home")
    everybody = _players(sheet.lineup) + _players(sheet.bench) + _players(sheet.reserves)
    assert _starter(match, Position.HOOKER) is not tired
    assert {id(one) for one in everybody} == {id(one) for one in HOME.lineup.matchday_squad() + RESERVES} and len(everybody) == 26
    match.kick_off()
    with pytest.raises(Refused):
        match.pick("home")


def test_the_captain_is_always_on_the_field():
    match, captain = _match(), HOME.lineup.captain
    match.substitute("home", Position.FLY_HALF, RESERVES[1])
    assert match.setup.home.lineup.captain in _players(match.sheet("home").lineup)
    match.substitute("home", Position.FLY_HALF, captain)
    assert match.setup.home.lineup.captain is captain


def test_a_favourite_who_is_left_out_is_forgotten():
    match, favourite = _match(), HOME.lineup.starters[Position.FULLBACK].player
    match.set_tactics("home", {"favored_player": favourite.name, "defensive_style": "blitz"})
    match.substitute("home", Position.FULLBACK, RESERVES[2])
    assert match.tactics["home"] == {"defensive_style": "blitz"}


# -- the plan -----------------------------------------------------------------------------------

def _bench(match):
    return _players(match.sheet("home").bench)


def test_a_plan_is_carried_out(engine):
    match = _match(engine)
    hooker, prop = _bench(match)[:2]
    match.plan_changes("home", [(prop, Position.LOOSEHEAD_PROP, 40), (hooker, Position.HOOKER, 20)])
    assert [change["minute"] for change in session_json(match)["home"]["plan"]] == [20, 40]
    match.kick_off()
    play_to(match, 18)
    assert _starter(match, Position.HOOKER) is not hooker
    play_to(match, 30)
    assert _starter(match, Position.HOOKER) is hooker and _starter(match, Position.LOOSEHEAD_PROP) is not prop
    match.plan_changes("home", [])  # he has changed his mind
    play_to(match, 60)
    assert _starter(match, Position.LOOSEHEAD_PROP) is not prop


def test_nobody_comes_on_without_a_plan_until_the_assistant_takes_over(engine):
    match = _match(engine, seed=8)
    match.kick_off()
    play_to(match, 79)
    injuries = [event for event in match.events if event.kind == "injury" and event.team == HOME.name]
    assert match.sheet("home").subs_used == len(injuries)


def test_the_assistant_keeps_to_the_plan(engine):
    match = _match(engine)
    scrum_half = _bench(match)[5]
    match.plan_changes("home", [(scrum_half, Position.SCRUM_HALF, 10)])
    match.simulate_to_the_end()
    while not match.finished:
        match.watch_for(1000)
    minutes = {stats.player.name: stats.minutes for stats in match.result().player_stats if stats.team == HOME.name}
    assert minutes[scrum_half.name] > 60 and match.sheet("home").subs_used > 4


def test_the_assistant_plans_the_usual_changes():
    match = _match()
    match.plan_changes("home", None)
    lineup, plan = match.setup.home.lineup, match.setup.plans["home"]
    assert sorted(plan) == sorted(usual_changes(lineup)) and len(plan) == 8
    assert all(lineup.bench[seat].familiarity(position) >= 0.9 and 50 <= minute <= 70 for seat, position, minute in plan)


def test_a_plan_has_to_make_sense():
    match = _match()
    hooker, prop = _bench(match)[:2]
    for changes in ([(RESERVES[0], Position.HOOKER, 50)], [(hooker, Position.HOOKER, 0)], [(hooker, Position.HOOKER, 80)],
                    [(hooker, Position.HOOKER, 50), (hooker, Position.LOCK_1, 60)],
                    [(hooker, Position.HOOKER, 50), (prop, Position.HOOKER, 60)]):
        with pytest.raises(Refused):
            match.plan_changes("home", changes)
    assert match.setup.plans["home"] == []


def test_nobody_who_has_just_come_on_goes_off_again(engine):
    match = _match(engine)
    hooker = _bench(match)[0]
    match.plan_changes("home", [(hooker, Position.HOOKER, 40)])
    match.kick_off()
    play_to(match, 5)
    match.substitute("home", Position.HOOKER, _bench(match)[1])
    play_to(match, 60)
    assert hooker in _bench(match)
