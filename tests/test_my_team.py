"""The user's own team in a tournament and in a season: it stays as it was left, whoever has
played is tired, and a restart changes nothing."""

import random

import pytest

from rugby_sim import saves
from rugby_sim.api_season import SEASONS_OPEN
from rugby_sim.match_sessions import SESSIONS
from rugby_sim.models.position import Position
from rugby_sim.open_games import close_all
from rugby_sim.webapp_state import _player_json, _register
from tests.app_client import get, ids, play_my_fixture, post
from tests.small_season import MY_TEAM, new_season, small_world, start, to_my_next_match
from tests.squads import make_player

TEAMS = ("Mine", "Second", "Third", "Fourth")


def _squad(name, each=3):
    rng = random.Random(name)
    players = [make_player(f"{name} {position.value} {number}", position, rng, 66 - 5 * number)
               for number in range(each) for position in Position]
    _register(players)
    return [_player_json(player) for player in players]


@pytest.fixture
def tournament():
    """A round robin of four. The line-up for my first match isn't the best one: the third
    full-back starts."""
    squads = {name: _squad(name) for name in TEAMS}
    third = next(player for player in squads["Mine"] if player["name"] == "Mine Fullback 2")
    lineup = post("/api/team/pick", player_ids=ids(squads["Mine"]), slots={"Fullback": third["id"]})
    return post("/api/tournament/start", type="custom", format="round_robin", teams=list(TEAMS), my_team="Mine", seed=4,
                squad_player_ids={name: ids(squad) for name, squad in squads.items()}, lineup=lineup)


def _my_side(state):
    match = get(f"/api/match_session/{state['fixture']['match']}")
    return match["id"], match[match["managed_sides"][0]], match["managed_sides"][0]


def _named(side):
    return {one["position"]: one["name"] for one in side["lineup"]}, [one["name"] for one in side["bench"]]


def test_my_line_up_my_tactics_and_my_plan_stay_for_the_next_match(tournament):
    match, side, name = _my_side(tournament)
    assert _named(side)[0]["Fullback"] == "Mine Fullback 2"
    hooker, seat = next(one for one in side["reserves"] if one["natural_position"] == "Hooker"), side["bench"][0]
    post(f"/api/match_session/{match}/call_up", side=name, instead_of=seat["id"], player_id=hooker["id"])
    post(f"/api/match_session/{match}/tactics", side=name, tactics={"defensive_style": "blitz"})
    before = post(f"/api/match_session/{match}/plan", side=name, changes=[
        {"player_id": hooker["id"], "position": "Hooker", "minute": 45}])[name]

    after = play_my_fixture("tournament", tournament)
    _match, side, _name = _my_side(after)
    out = {one["name"] for one in side["absent"]}
    kept = [(place, was) for place, was in _named(before)[0].items() if was not in out]
    assert len(kept) >= 12 and all(_named(side)[0][place] == was for place, was in kept)
    assert hooker["name"] in out or _named(side)[1][0] == hooker["name"]
    assert side["tactics"] == {"defensive_style": "blitz"}
    assert [(change["position"], change["minute"]) for change in side["plan"]] == [("Hooker", 45)]


def test_who_has_played_is_tired_in_the_next_match(tournament):
    fresh = tournament["squad"]
    assert len(fresh) == 45 and {one["condition"] for one in fresh} == {100} and not any(one["minutes"] for one in fresh)
    after = play_my_fixture("tournament", tournament)
    squad = {one["name"]: one for one in after["squad"]}
    _match, side, _name = _my_side(after)
    for one in side["lineup"] + side["bench"] + side["reserves"]:
        assert one["condition"] == squad[one["name"]]["condition"]
    minutes = {name: one["minutes"] for name, one in squad.items() if not one["out"]}
    longest, never = max(minutes, key=minutes.get), min(minutes, key=minutes.get)
    assert minutes[longest] >= 80 and squad[longest]["condition"] < 96 and squad[longest]["rating"]
    assert minutes[never] == 0 and squad[never]["condition"] == 100 and squad[never]["rating"] is None
    assert {one["name"] for one in side["absent"]} == {name for name, one in squad.items() if one["out"]}


@pytest.fixture
def my_season(monkeypatch):
    small_world(monkeypatch)
    session = new_season()
    return start(session), session


def _change_something(session):
    """The best leader on the bench starts as a full-back, and a plan is made."""
    [side] = session.match.setup.managed_sides
    player = session.match.sheet(side).bench[6].player
    session.match.substitute(side, Position.FULLBACK, player)
    session.match.plan_changes(side, None)
    return player.name


def _full_back(session):
    return session.match.sheet(session.match.setup.managed_sides[0]).at(Position.FULLBACK).player


def test_my_team_survives_a_restart_of_a_season(my_season):
    session_id, session = my_season
    name = _change_something(session)
    to_my_next_match(session)
    waiting, plan = _full_back(session).name, session.sheet.plan
    condition = session.match.setup.initial_condition.values()
    close_all()
    get(f"/api/season/{session_id}")
    again = SEASONS_OPEN.games[session_id]
    assert again is not session and _full_back(again).name == waiting and again.sheet.plan == plan != []
    assert sorted(again.match.setup.initial_condition.values()) == sorted(condition)
    assert name == waiting or session.availability.is_sidelined(MY_TEAM, next(p for p in session.squad if p.name == name))


def test_a_season_from_before_there_was_a_team_sheet_goes_on(my_season, monkeypatch):
    session_id, session = my_season
    to_my_next_match(session)
    content = saves.read_save(session_id)
    del content["sheet"]
    monkeypatch.setattr(saves, "SAVE_VERSION", 2)
    saves.write_save(session_id, {"mode": "season", "title": "", "results": 1}, content)
    close_all()
    state = get(f"/api/season/{session_id}")
    assert state["status"] == "paused" and len(SESSIONS[state["fixture"]["match"]].setup.home.lineup.starters) == 15
